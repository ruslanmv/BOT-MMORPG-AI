# Learned models and transfer
- [Wall eyes results, runs 1 and 2](../../../learning-lab/results-2026-12-29-wall-eyes.md) (branch pc/eyes-from-luanti): Luanti -> Genshin
  transfer, the deployed eyes, the area split and the fixes from ChatGPT's review.
- [Generalist pre-training: BASALT and OpenAI VPT](../../../learning-lab/generalist-pretraining-analysis.md): our small walker on 2 GB failed;
  VPT zero-shot predicts players better; VPT as frozen eyes transfers to Genshin (AUC 0.931 vs 0.853 untrained).
- Datasets: `devtools/learning_lab/video_features.py` (run videos -> 2 frames/s + labels; private copy on Hugging Face, no videos).
