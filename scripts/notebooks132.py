"""Build standalone notebooks using the same prompt compiler as Studio."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = {
    "text_encoder/model.fp16.safetensors": "660c6f5b1abae9dc498ac2d21e1347d2abdb0cf6c0c0c8576cd796491d9a6cdd",
    "text_encoder_2/model.fp16.safetensors": "ec310df2af79c318e24d20511b601a591ca8cd4f1fce1d8dff822a356bcdb1f4",
    "unet/diffusion_pytorch_model.fp16.safetensors": "83e012a805b84c7ca28e5646747c90a243c65c8ba4f070e2d7ddc9d74661e139",
    "vae/diffusion_pytorch_model.fp16.safetensors": "bcb60880a46b63dea58e9bc591abe15f8350bde47b405f9c38f4be70c6161e68",
}
FILES = {
    "model_index.json": 609,
    "scheduler/scheduler_config.json": 479,
    "text_encoder/config.json": 565,
    "text_encoder/model.fp16.safetensors": 246144152,
    "text_encoder_2/config.json": 575,
    "text_encoder_2/model.fp16.safetensors": 1389382176,
    "tokenizer/merges.txt": 524619,
    "tokenizer/special_tokens_map.json": 472,
    "tokenizer/tokenizer_config.json": 737,
    "tokenizer/vocab.json": 1059962,
    "tokenizer_2/merges.txt": 524619,
    "tokenizer_2/special_tokens_map.json": 460,
    "tokenizer_2/tokenizer_config.json": 725,
    "tokenizer_2/vocab.json": 1059962,
    "unet/config.json": 1680,
    "unet/diffusion_pytorch_model.fp16.safetensors": 5135149760,
    "vae/config.json": 642,
    "vae/diffusion_pytorch_model.fp16.safetensors": 167335342,
}


def notebook(platform):
    source = (ROOT / "notebooks/runtime132.txt").read_text(encoding="utf8")
    compat = (ROOT / "services/generation/compat.py").read_text(encoding="utf8")
    source = source.replace("# COMPAT", compat)
    compiler = (ROOT / "services/local/sketch.py").read_text(encoding="utf8")
    compiler = compiler[
        compiler.index("PRESETS =") : compiler.index("class Endpoint")
    ].strip()
    source = source.replace('PLATFORM = "kaggle"', f'PLATFORM = "{platform}"')
    source = source.replace(
        "# SNAPSHOT", f"FILES = {FILES!r}\nWEIGHTS = {WEIGHTS!r}"
    ).replace("# COMPILER", compiler)
    cells = []

    def add(kind, body):
        cell = dict(
            cell_type=kind,
            metadata={},
            id=f"stitch-{len(cells):02}",
            source=body.strip().splitlines(True),
        )
        if kind == "code":
            cell.update(outputs=[], execution_count=None)
            compile(body, "notebook", "exec")
        cells.append(cell)

    add(
        "markdown",
        f"""# StitchAI • SDXL smoke and revision lab | {platform.title()}
Use a fresh private GPU session with internet enabled. No credentials, server or dataset attachment required. Review the [model license](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/LICENSE.md) before running the download cell (6.94 GB before cache reuse). Keep the platform's existing CUDA stack.

Run code cells 1 through 6, then 9. Leave SMOKE selected. The first result is a lotus with DPM-Solver++ and model CPU offload on GPU 0. Cells 7 and 8 are disabled unless explicitly enabled after review. DEVELOPMENT requires a validated smoke checkpoint. INDEPENDENT is locked. To resume set RESUME_ZIP to your original private checkpoint path alongside its .sha256 and .jsonl before cell 1. Save all three files before shutdown. Do not publish notebook outputs.""",
    )
    for number, section in enumerate(source.split("# %% ")[1:], 1):
        heading, code = section.split("\n", 1)
        add("markdown", f"## {number}. {heading}")
        add("code", code.strip() + "\n")
    return dict(
        cells=cells,
        metadata={
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {"name": "python"},
        },
        nbformat=4,
        nbformat_minor=5,
    )


if __name__ == "__main__":
    for platform in ("kaggle", "colab"):
        path = ROOT / f"notebooks/stitchai_phase13_2_{platform}.ipynb"
        path.write_text(
            json.dumps(notebook(platform), indent=1, ensure_ascii=False) + "\n",
            encoding="utf8",
            newline="\n",
        )
