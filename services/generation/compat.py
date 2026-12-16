"""Shared with the offline notebook generator. No GPU imports at module load."""

import inspect
import re


def precision_kwargs(loader, version, fp16):
    """Use explicit parameters when present. Diffusers also exposes **kwargs loaders."""
    params = inspect.signature(loader).parameters
    if "dtype" in params:
        return {"dtype": fp16}
    if "torch_dtype" in params:
        return {"torch_dtype": fp16}
    release = re.match(r"^(\d+)\.(\d+)", version)
    modern = release and tuple(map(int, release.groups())) >= (0, 42)
    return {"dtype" if modern else "torch_dtype": fp16}


def configure_vae(pipe):
    settings = {}
    for name in ("slicing", "tiling"):
        method = getattr(getattr(pipe, "vae", None), "enable_" + name, None)
        if not callable(method):
            method = getattr(pipe, "enable_vae_" + name, None)
        settings["vae_" + name] = callable(method)
        if callable(method):
            method()
    return settings


class OffloadedSDXL:
    """Serial pipelines share modules, so only the active pipeline owns hooks."""

    def __init__(self, text, image_class):
        self.text = text
        self.image_class = image_class
        self.image = None
        self.active = None
        self.settings = configure_vae(text)
        self.select(False)

    def select(self, guided):
        target = self.image if guided else self.text
        if target is not None and target is self.active:
            return target
        if self.active is not None:
            remove = getattr(self.active, "remove_all_hooks", None)
            if not callable(remove):
                raise RuntimeError(
                    "Cannot safely switch shared offload hooks on this Diffusers build"
                )
            remove()
            self.active = None
        if target is None:
            target = self.image = self.image_class(
                **self.text.components, add_watermarker=False
            )
        enable = getattr(target, "enable_model_cpu_offload", None)
        if not callable(enable):
            raise RuntimeError(
                "Model CPU offloading requires compatible Diffusers and Accelerate"
            )
        enable(gpu_id=0)
        self.active = target
        return target


def scheduler_details(pipe):
    cfg = pipe.scheduler.config
    keys = (
        "algorithm_type",
        "solver_order",
        "solver_type",
        "prediction_type",
        "timestep_spacing",
        "use_karras_sigmas",
        "lower_order_final",
        "final_sigmas_type",
        "beta_schedule",
        "num_train_timesteps",
        "steps_offset",
    )
    return {k: cfg[k] for k in keys if k in cfg}
