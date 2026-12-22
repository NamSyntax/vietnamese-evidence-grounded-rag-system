"""Optional BGE-M3 adapters. Importing the lexical application never imports PyTorch."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Embedding:
    dense: list[float]
    sparse: dict[int, float]


def max_weights(ids: list[int], weights: list[float], skip: set[int]) -> dict[int, float]:
    """BGE-M3 lexical weights are token-wise maxima, without per-document rescaling."""
    sparse: dict[int, float] = {}
    for token, weight in zip(ids, weights, strict=True):
        if token not in skip and weight > sparse.get(token, 0.0):
            sparse[token] = weight
    return sparse


class _Transformer:
    def __init__(self, path: str, device: str, offline: bool, *, classification: bool):
        import torch
        from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

        kwargs: dict[str, Any] = {"local_files_only": offline, "trust_remote_code": False}
        self.tokenizer = AutoTokenizer.from_pretrained(path, **kwargs)
        loader = AutoModelForSequenceClassification if classification else AutoModel
        self.device = torch.device(device)
        self.dtype = torch.float16 if self.device.type == "cuda" else torch.float32
        self.model = (
            loader.from_pretrained(path, **kwargs, torch_dtype=self.dtype, weights_only=True)
            .to(self.device)
            .eval()
        )

    def _tokens(self, texts: list[str], pairs: list[str] | None = None) -> Any:
        return self.tokenizer(
            texts, pairs, return_tensors="pt", padding=True, truncation=True, max_length=1024
        ).to(self.device)


class BGEEncoder(_Transformer):
    def __init__(self, path: str, device: str, offline: bool):
        import torch
        from huggingface_hub import hf_hub_download

        super().__init__(path, device, offline, classification=False)
        weights = (
            Path(path) / "sparse_linear.pt"
            if Path(path).is_dir()
            else Path(hf_hub_download(path, "sparse_linear.pt", local_files_only=offline))
        )
        self.sparse = torch.nn.Linear(self.model.config.hidden_size, 1)
        self.sparse.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
        self.sparse.to(self.device, dtype=self.dtype).eval()
        self.skip = {
            self.tokenizer.cls_token_id,
            self.tokenizer.eos_token_id,
            self.tokenizer.pad_token_id,
            self.tokenizer.unk_token_id,
        }

    def encode(self, texts: list[str]) -> list[Embedding]:
        import torch

        with torch.inference_mode():
            batch = self._tokens(texts)
            states = self.model(**batch).last_hidden_state
            dense = torch.nn.functional.normalize(states[:, 0].float(), dim=-1)
            sparse = self.sparse(states).squeeze(-1).relu()
            if not (torch.isfinite(dense).all() and torch.isfinite(sparse).all()):
                raise ArithmeticError("BGE-M3 produced non-finite embeddings")
            return [
                Embedding(vector, max_weights(tokens, weights, self.skip))
                for vector, tokens, weights in zip(
                    dense.tolist(), batch["input_ids"].tolist(), sparse.tolist(), strict=True
                )
            ]


class BGEReranker(_Transformer):
    def __init__(self, path: str, device: str, offline: bool):
        super().__init__(path, device, offline, classification=True)

    def score(self, query: str, texts: list[str]) -> list[float]:
        import torch

        with torch.inference_mode():
            batch = self._tokens([query] * len(texts), texts)
            logits = self.model(**batch).logits.float().squeeze(-1)
            if not torch.isfinite(logits).all():
                raise ArithmeticError("BGE reranker produced non-finite scores")
            return logits.sigmoid().tolist()
