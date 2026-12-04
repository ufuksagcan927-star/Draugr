"""Küçük bir GPT: RoPE konum kodlaması, RMSNorm, SwiGLU, bağlı gömme. Sıfırdan eğitilir."""
import math
from dataclasses import dataclass

import torch
import torch.nn as nn
import torch.nn.functional as F


@dataclass
class Ayar:
    sozluk: int = 32000
    n_katman: int = 8
    n_bas: int = 8
    d_model: int = 512
    blok: int = 1024
    dropout: float = 0.0


class RMSNorm(nn.Module):
    def __init__(self, d, eps=1e-6):
        super().__init__()
        self.eps = eps
        self.w = nn.Parameter(torch.ones(d))

    def forward(self, x):
        return x * torch.rsqrt(x.float().pow(2).mean(-1, keepdim=True) + self.eps).type_as(x) * self.w


def rope_tablosu(bas_boyu, uzunluk, taban=10000.0):
    frek = 1.0 / (taban ** (torch.arange(0, bas_boyu, 2).float() / bas_boyu))
    t = torch.arange(uzunluk).float()
    acilar = torch.outer(t, frek)
    return torch.cos(acilar), torch.sin(acilar)


def rope_uygula(x, cos, sin):
    # x: (B, H, T, D)
    x1, x2 = x[..., 0::2], x[..., 1::2]
    c, s = cos[: x.shape[2]][None, None], sin[: x.shape[2]][None, None]
    y = torch.stack((x1 * c - x2 * s, x1 * s + x2 * c), dim=-1)
    return y.flatten(-2).type_as(x)


class Dikkat(nn.Module):
    def __init__(self, a: Ayar):
        super().__init__()
        self.h, self.d = a.n_bas, a.d_model // a.n_bas
        self.qkv = nn.Linear(a.d_model, 3 * a.d_model, bias=False)
        self.cik = nn.Linear(a.d_model, a.d_model, bias=False)
        self.dropout = a.dropout

    def forward(self, x, cos, sin):
        B, T, C = x.shape
        q, k, v = self.qkv(x).split(C, dim=2)
        q, k, v = (t.view(B, T, self.h, self.d).transpose(1, 2) for t in (q, k, v))
        q, k = rope_uygula(q, cos, sin), rope_uygula(k, cos, sin)
        y = F.scaled_dot_product_attention(q, k, v, is_causal=True,
                                           dropout_p=self.dropout if self.training else 0.0)
        return self.cik(y.transpose(1, 2).contiguous().view(B, T, C))


class MLP(nn.Module):
    def __init__(self, a: Ayar):
        super().__init__()
        gizli = int(8 * a.d_model / 3 / 64 + 0.999) * 64
        self.gate = nn.Linear(a.d_model, gizli, bias=False)
        self.up = nn.Linear(a.d_model, gizli, bias=False)
        self.down = nn.Linear(gizli, a.d_model, bias=False)

    def forward(self, x):
        return self.down(F.silu(self.gate(x)) * self.up(x))


class Blok(nn.Module):
    def __init__(self, a: Ayar):
        super().__init__()
        self.n1, self.att, self.n2, self.mlp = RMSNorm(a.d_model), Dikkat(a), RMSNorm(a.d_model), MLP(a)

    def forward(self, x, cos, sin):
        x = x + self.att(self.n1(x), cos, sin)
        return x + self.mlp(self.n2(x))


class GPT(nn.Module):
    def __init__(self, a: Ayar):
        super().__init__()
        self.a = a
        self.gom = nn.Embedding(a.sozluk, a.d_model)
        self.bloklar = nn.ModuleList(Blok(a) for _ in range(a.n_katman))
        self.son_norm = RMSNorm(a.d_model)
        self.bas = nn.Linear(a.d_model, a.sozluk, bias=False)
        self.bas.weight = self.gom.weight
        cos, sin = rope_tablosu(a.d_model // a.n_bas, a.blok)
        self.register_buffer("cos", cos, persistent=False)
        self.register_buffer("sin", sin, persistent=False)
        self.apply(self._ilk)
        for n, p in self.named_parameters():
            if n.endswith("cik.weight") or n.endswith("down.weight"):
                nn.init.normal_(p, 0.0, 0.02 / math.sqrt(2 * a.n_katman))

    @staticmethod
    def _ilk(m):
        if isinstance(m, nn.Linear):
            nn.init.normal_(m.weight, 0.0, 0.02)
        elif isinstance(m, nn.Embedding):
            nn.init.normal_(m.weight, 0.0, 0.02)

    def parametre_sayisi(self):
        return sum(p.numel() for p in self.parameters())

    def forward(self, idx, hedef=None, maske=None):
        x = self.gom(idx)
        for b in self.bloklar:
            x = b(x, self.cos, self.sin)
        logit = self.bas(self.son_norm(x))
        if hedef is None:
            return logit, None
        kayip = F.cross_entropy(logit.float().view(-1, logit.size(-1)), hedef.view(-1), reduction="none")
        if maske is None:
            return logit, kayip.mean()
        m = maske.view(-1).float()
        return logit, (kayip * m).sum() / m.sum().clamp(min=1.0)

    def optimizer(self, lr, wd, betas=(0.9, 0.95), cihaz="cuda"):
        karar = [p for p in self.parameters() if p.dim() >= 2]
        diger = [p for p in self.parameters() if p.dim() < 2]
        gruplar = [{"params": karar, "weight_decay": wd}, {"params": diger, "weight_decay": 0.0}]
        return torch.optim.AdamW(gruplar, lr=lr, betas=betas, fused=(cihaz == "cuda"))

    @torch.no_grad()
    def uret(self, idx, n_yeni, sicaklik=0.7, top_k=40, dur=None):
        for _ in range(n_yeni):
            girdi = idx[:, -self.a.blok:]
            logit, _ = self(girdi)
            logit = logit[:, -1, :].float()
            if sicaklik <= 0:
                yeni = logit.argmax(-1, keepdim=True)
            else:
                logit = logit / sicaklik
                if top_k:
                    v, _ = torch.topk(logit, min(top_k, logit.size(-1)))
                    logit[logit < v[:, [-1]]] = -float("inf")
                yeni = torch.multinomial(F.softmax(logit, -1), 1)
            idx = torch.cat([idx, yeni], 1)
            if dur is not None and int(yeni[0, 0]) == dur:
                break
        return idx
