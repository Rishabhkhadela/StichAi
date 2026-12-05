"""Create deterministic raster fixtures for Phase 3 geometry validation."""
from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "datasets" / "synthetic" / "phase3"
def canvas(size=(160, 120), background=(0, 0, 0, 0)):
    return Image.new("RGBA", size, background)
def save_png(name: str, image: Image.Image) -> None:
    image.save(OUT / name, format="PNG", optimize=False)
def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    image = canvas((360, 100)); d = ImageDraw.Draw(image); red = (224, 42, 46, 255)
    d.polygon([(8,86),(34,12),(60,86)],fill=red); d.polygon([(25,62),(34,39),(43,62)],fill=(0,0,0,0))
    d.rectangle((72,13,87,86),fill=red); d.ellipse((77,12,126,51),fill=red); d.ellipse((77,48,130,87),fill=red)
    d.ellipse((90,22,113,38),fill=(0,0,0,0)); d.ellipse((90,60,116,76),fill=(0,0,0,0))
    d.ellipse((145,12,221,88),fill=red); d.ellipse((162,29,204,71),fill=(0,0,0,0))
    d.rectangle((240,13,256,87),fill=red); d.ellipse((244,12,316,63),fill=red); d.ellipse((260,27,299,48),fill=(0,0,0,0))
    d.rectangle((322,13,338,87),fill=red); d.ellipse((326,12,358,58),fill=red); d.polygon([(334,53),(348,51),(360,87),(344,87)],fill=red)
    d.ellipse((337,27,351,43),fill=(0,0,0,0)); save_png("letters_A_B_O_P_R_holes.png",image)
    image=canvas(); d=ImageDraw.Draw(image); blue=(35,105,205,255)
    d.ellipse((12,26,58,72),fill=blue); d.rectangle((82,20,126,78),fill=blue); d.polygon([(142,78),(154,23),(168,78)],fill=blue)
    save_png("disconnected_same_color.png",image)
    image=canvas((180,100)); d=ImageDraw.Draw(image); d.rectangle((15,18,89,82),fill=(220,50,50,255)); d.rectangle((90,18,164,82),fill=(240,50,50,255))
    save_png("similar_intentional_colors.png",image)
    image=canvas((150,110)); d=ImageDraw.Draw(image); gold=(246,183,33,255)
    d.polygon([(18,80),(28,25),(38,80),(32,80),(28,57),(24,80)],fill=gold); d.rectangle((52,47,96,51),fill=gold); d.rectangle((70,30,74,70),fill=gold); d.point((121,41),fill=(255,255,255,255))
    save_png("thin_details_and_single_pixel.png",image)
    image=canvas((128,96)); d=ImageDraw.Draw(image); d.ellipse((20,10,108,98),fill=(30,160,90,255)); d.ellipse((40,30,88,78),fill=(0,0,0,0)); d.ellipse((53,43,75,65),fill=(49,99,190,255))
    save_png("nested_ring_hole_and_island.png",image)
    image=canvas((100,80)); d=ImageDraw.Draw(image); d.polygon([(12,12),(76,12),(76,24),(27,24),(27,65),(12,65)],fill=(140,55,190,255)); save_png("concave_L_shape.png",image)
    image=canvas((80,80)); ImageDraw.Draw(image).point((37,38),fill=(255,255,255,255)); save_png("single_pixel_white_detail.png",image)
    image=canvas((80,80)); d=ImageDraw.Draw(image); d.point((20,20),fill=(20,100,220,255)); d.point((21,21),fill=(20,100,220,255)); save_png("diagonal_pixel_contacts.png",image)
    image=Image.new("RGB",(192,128),(255,255,255)); d=ImageDraw.Draw(image); d.ellipse((28,20,164,108),fill=(221,46,42)); d.ellipse((64,40,128,88),fill=(255,255,255)); d.polygon([(88,24),(144,64),(88,104)],fill=(35,88,190)); image.save(OUT/"jpeg_compression_artifacts.jpg",format="JPEG",quality=19,subsampling=2,optimize=False)
    image=canvas((140,100)); d=ImageDraw.Draw(image); d.ellipse((24,17,116,83),fill=(0,0,0,0)); d.ellipse((34,27,106,73),fill=(27,143,199,220)); d.rectangle((9,43,40,57),fill=(242,177,35,255)); save_png("transparent_artwork.png",image)
    image=canvas((100,80)); ImageDraw.Draw(image).polygon([(10,15),(70,10),(55,32),(80,55),(45,70),(25,52),(12,68)],fill=(65,170,95,255)); save_png("concave_multi-turn.png",image)
    print(f"Created {len(tuple(OUT.iterdir()))} Phase 3 fixtures in {OUT}")
if __name__ == "__main__": main()
