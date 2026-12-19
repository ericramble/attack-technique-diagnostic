"""Models of the factorial design: simple baselines and the three deep architectures.

Every fit sees training data only. Predictions return, per test sequence, the
predicted label and the labels ordered by score (for Top-k).
"""
from __future__ import annotations

from collections import Counter
from typing import Dict, List, Sequence, Tuple

import numpy as np

from experiments import config as C
from experiments.data import build_vocab, encode


# ------------------------------------------------------------ simple models
def bag_features(tokens: Sequence[str]) -> Dict[str, float]:
    c: Dict[str, float] = Counter(tokens)
    c.update(Counter(f"{a}>{b}" for a, b in zip(tokens, tokens[1:])))
    c["__loglen"] = float(np.log1p(len(tokens)))
    return c


def fit_predict_sklearn(model: str, seed_index: int, train_tokens, train_y, test_tokens, label_space):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import MaxAbsScaler

    train_y = np.asarray(train_y)
    if model == "majority":
        top = Counter(train_y.tolist()).most_common()
        order = [t for t, _ in top] + [t for t in label_space if t not in dict(top)]
        return [order[0]] * len(test_tokens), [order[:5]] * len(test_tokens), {}
    vec = DictVectorizer()
    X_train = vec.fit_transform([bag_features(t) for t in train_tokens])   # vocabulary from training only
    X_test = vec.transform([bag_features(t) for t in test_tokens])
    if model == "logreg":
        clf = make_pipeline(MaxAbsScaler(), LogisticRegression(C=C.LR_C, max_iter=C.LR_MAX_ITER, class_weight="balanced"))
    elif model == "rf":
        clf = RandomForestClassifier(C.RF_TREES, class_weight="balanced", random_state=seed_index, n_jobs=-1)
    else:
        raise ValueError(model)
    clf.fit(X_train, train_y)
    proba = clf.predict_proba(X_test)
    classes = np.asarray(clf.classes_)
    order = np.argsort(-proba, axis=1)
    pred = classes[order[:, 0]].tolist()
    topk = [classes[row[:5]].tolist() for row in order]
    return pred, topk, {"n_features": int(X_train.shape[1])}


# ------------------------------------------------------------ deep models
class _TokenData:
    def __init__(self, tokens, labels, vocab, label2id):
        import torch
        enc = [encode(t, vocab) for t in tokens]
        self.ids = torch.tensor([e[0] for e in enc], dtype=torch.long)
        self.lengths = torch.tensor([e[1] for e in enc], dtype=torch.long)
        self.y = torch.tensor([label2id.get(l, 0) for l in labels], dtype=torch.long)

    def __len__(self):
        return len(self.y)

    def __getitem__(self, i):
        return {"input_ids": self.ids[i], "length": self.lengths[i], "label": self.y[i]}


def fit_predict_deep(model: str, strategy: str, seed: int, train_tokens, train_y, test_tokens, label_space, device):
    import torch
    from torch.utils.data import DataLoader

    from retrain.run import build_model
    from retrain.train_core import balanced_class_weights, train_fold

    label2id = {t: i for i, t in enumerate(label_space)}
    vocab = build_vocab(train_tokens)
    train_data = _TokenData(train_tokens, train_y, vocab, label2id)
    y_ids = train_data.y.numpy()
    holder = {}
    losses = train_fold(
        build_model=lambda: build_model(model, len(vocab), len(label_space)),
        train_data=train_data, class_weights=balanced_class_weights(y_ids, len(label_space)),
        lr=C.DEEP_LR[(model, strategy)], seed=seed, epochs=C.EPOCHS, snapshot_epochs=(C.EPOCHS,),
        on_snapshot=lambda epoch, state: holder.update(state=state),
        batch_size=C.BATCH_SIZE, weight_decay=C.WEIGHT_DECAY, max_grad_norm=C.MAX_GRAD_NORM, device=device)
    net = build_model(model, len(vocab), len(label_space))
    net.load_state_dict(holder["state"], strict=True)
    net.to(device).eval()
    test_data = _TokenData(test_tokens, [label_space[0]] * len(test_tokens), vocab, label2id)
    logits = []
    with torch.no_grad():
        for batch in DataLoader(test_data, batch_size=C.BATCH_SIZE, shuffle=False):
            logits.append(net(batch["input_ids"].to(device), batch["length"].to(device)).cpu())
    logits = torch.cat(logits).numpy()
    order = np.argsort(-logits, axis=1)
    classes = np.asarray(label_space)
    test_unk = float(np.mean([vocab.get(t, 1) == 1 for seq in test_tokens for t in seq])) if test_tokens else 0.0
    return (classes[order[:, 0]].tolist(), [classes[r[:5]].tolist() for r in order],
            {"train_loss": losses, "vocab_size": len(vocab), "test_token_unk_share": test_unk})
