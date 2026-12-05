from io import BytesIO
from pathlib import Path
from typing import BinaryIO
import warnings
from PIL import Image,ImageFilter,ImageOps,UnidentifiedImageError
from .models import BackgroundMode,ImageFormat,PreprocessConfig,PreprocessResult
class ImageValidationError(ValueError):
    """Unsupported, corrupt, or unsafe image input."""
_SIGS = {ImageFormat.PNG: bytes.fromhex("89504e470d0a1a0a"), ImageFormat.JPEG: bytes.fromhex("ffd8ff")}
def _read(source,limit):
    if isinstance(source,(str,Path)):
        try:
            with open(source,"rb") as f: data=f.read(limit+1)
        except OSError as e: raise ImageValidationError(f"cannot read image: {e}") from e
    elif isinstance(source,(bytes,bytearray)): data=bytes(source[:limit+1])
    elif hasattr(source,"read"): data=source.read(limit+1)
    else: raise TypeError("source must be bytes, path, or binary file object")
    if len(data)>limit: raise ImageValidationError(f"file exceeds maximum of {limit} bytes")
    return data
def load_image(source:bytes|bytearray|str|Path|BinaryIO,config:PreprocessConfig|None=None)->PreprocessResult:
    """Validate PNG/JPEG; preserve alpha unless compositing is explicit."""
    cfg=config or PreprocessConfig(); data=_read(source,cfg.max_file_bytes)
    fmt=next((f for f,s in _SIGS.items() if data.startswith(s)),None)
    if fmt is None: raise ImageValidationError("unsupported signature; PNG and JPEG only")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            im=Image.open(BytesIO(data))
            if im.format!=fmt.value: raise ImageValidationError("signature and decoded format do not match")
            w,h=im.size
            if w<=0 or h<=0 or w*h>cfg.max_pixels: raise ImageValidationError(f"image exceeds maximum of {cfg.max_pixels} pixels")
            im.verify(); im=Image.open(BytesIO(data)); original=im.size
            orientation=im.getexif().get(274,1); im=ImageOps.exif_transpose(im); rgba=im.convert("RGBA")
            transparent=rgba.getchannel("A").getextrema()!=(255,255)
            if cfg.background_mode==BackgroundMode.COMPOSITE:
                rgba=Image.alpha_composite(Image.new("RGBA",rgba.size,(*cfg.background_color,255)),rgba)
            if cfg.denoise_radius: rgba=rgba.filter(ImageFilter.MedianFilter(2*cfg.denoise_radius+1))
            return PreprocessResult(rgba,fmt,original,rgba.size,transparent,orientation not in (0,1),cfg.background_mode,cfg.denoise_radius)
    except ImageValidationError: raise
    except Image.DecompressionBombError as e:
        raise ImageValidationError(f"image exceeds Pillow decompression safety limit: {e}") from e
    except (UnidentifiedImageError,OSError,SyntaxError,ValueError,Warning) as e: raise ImageValidationError(f"invalid or corrupt image: {e}") from e
class ImagePreprocessor:
    def __init__(self,config:PreprocessConfig|None=None): self.config=config or PreprocessConfig()
    def process(self,source): return load_image(source,self.config)
