"""Global attention head from the RSNA train004 experiment."""

import math

import timm
import torch
from torch import nn


class KneeClassifier(nn.Module):
    def __init__(self, backbone="resnet34.a1_in1k", pretrained=False, dropout=0.25):
        super().__init__()
        self.encoder = timm.create_model(backbone, pretrained=pretrained, num_classes=0)
        dim = self.encoder.num_features
        self.project = nn.Sequential(nn.LayerNorm(dim), nn.Linear(dim, 512), nn.GELU())
        self.slot_embedding = nn.Embedding(5, 512)
        self.position_embedding = nn.Linear(3, 512)
        nn.init.normal_(self.slot_embedding.weight, std=0.02)
        nn.init.normal_(self.position_embedding.weight, std=0.02)
        nn.init.zeros_(self.position_embedding.bias)
        self.attention_v = nn.Linear(512, 128)
        self.attention_u = nn.Linear(512, 128)
        self.attention_out = nn.Linear(128, 12)
        self.classifier = nn.Linear(512, 12)
        self.dropout = nn.Dropout(dropout)
        self.mean_gate = nn.Parameter(torch.full((12,), -1.38629436))  # initial 20% residual

    def forward(self, images, slots, positions, valid):
        batch, windows = images.shape[:2]
        features = self.encoder(images.flatten(0, 1)).reshape(batch, windows, -1)
        features = self.project(features)
        phase = torch.stack([positions, torch.sin(math.pi * positions),
                             torch.cos(math.pi * positions)], dim=-1)
        features = features + self.slot_embedding(slots) + self.position_embedding(phase)
        scores = self.attention_out(torch.tanh(self.attention_v(features))
                                    * torch.sigmoid(self.attention_u(features)))
        scores = scores.float().masked_fill(~valid[..., None], -1e4)
        attention = torch.softmax(scores, dim=1)
        instance_logits = self.classifier(self.dropout(features)).float()
        attended = (attention * instance_logits).sum(dim=1)
        mean = (instance_logits * valid[..., None]).sum(dim=1) / valid.sum(dim=1)[:, None].clamp_min(1)
        gate = torch.sigmoid(self.mean_gate)
        return (1 - gate) * attended + gate * mean
