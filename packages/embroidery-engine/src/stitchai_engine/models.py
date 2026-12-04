from dataclasses import dataclass
from enum import Enum
from PIL import Image
class ImageFormat(str,Enum):
    PNG="PNG"
    JPEG="JPEG"
class BackgroundMode(str,Enum):
    PRESERVE="preserve"
    COMPOSITE="composite"
@dataclass(frozen=True)
class PreprocessConfig:
    max_file_bytes:int=10*1024*1024
    max_pixels:int=40_000_000
    background_mode:BackgroundMode=BackgroundMode.PRESERVE
    background_color:tuple[int,int,int]=(255,255,255)
    denoise_radius:int=0
    def __post_init__(self):
        if self.max_file_bytes<=0 or self.max_pixels<=0: raise ValueError("limits must be positive")
        if not 0<=self.denoise_radius<=10: raise ValueError("denoise_radius must be 0..10")
        if len(self.background_color)!=3 or any(not 0<=c<=255 for c in self.background_color): raise ValueError("background_color must be three byte values")
@dataclass(frozen=True)
class PreprocessResult:
    image:Image.Image
    format:ImageFormat
    original_size:tuple[int,int]
    normalized_size:tuple[int,int]
    had_transparency:bool
    exif_orientation_applied:bool
    background_mode:BackgroundMode
    denoise_radius:int
