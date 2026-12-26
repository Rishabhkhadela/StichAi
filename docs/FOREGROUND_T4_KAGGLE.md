# Running the foreground study on a free T4

`notebooks/FOREGROUND_T4.ipynb` has **not been run on a T4** yet. Its cells were run here once, on two pictures, with a small stand-in for the model, without a card and without the installation and the download. So the logic is tested, but not the setup on Kaggle, the card, or any speed. This run is optional. Nothing in StitchAI needs an AI model.

The result is a set of masks and proposed areas. A person checks the areas in the Studio under **Load proposed areas**. They change no design by themselves.

## Steps

1. Make a small copy of the checkout, about 8 MB. It holds the scripts, the engine and the 20 credited public pictures, and nothing private. In PowerShell, in the repository:

   ```powershell
   git archive --format=zip --add-virtual-file="COMMIT.txt:$(git rev-parse HEAD)" -o ..\study_checkout.zip HEAD scripts datasets/complex_artwork packages/embroidery-engine/src
   ```

   It takes the last commit. Changes that are not committed are not in it.

2. On Kaggle, make a new **private** dataset from this zip. Kaggle unpacks it.
3. Make a new notebook, choose **File, Import notebook**, and take `notebooks/FOREGROUND_T4.ipynb`. Attach the dataset.
4. In the settings of the notebook, choose the accelerator **GPU T4**, and turn **Internet** on. Kaggle asks for a confirmed phone number for both. Keep the notebook private.
5. For a short trial, set `FIRST = 2` in the first cell. For the whole study, leave it at 0.
6. **Run All.** The model takes seconds per picture on a card. The conversions by the engine run on the processor and take most of the time, about a minute per picture on the computer here, up to three at once.
7. Download `foreground_t4_results.zip` from the output, and copy the line with its SHA-256 from the last cell.

## What must be true

| Check | Where |
|---|---|
| The card did the work: `providers` is `CUDAExecutionProvider`. The notebook stops otherwise. | `ai_runtime.json` |
| Name and driver of the card, versions of Python and all libraries, hash of the model and of the script | `ai_runtime.json`, `runs` |
| Highest memory of the program, and of the card before and during the run | `peak_memory_mb`, `card_memory_mb` |
| Time of the first picture, and the median of the later ones. The first one also prepares the card. | `first_model_seconds`, `later_model_seconds` |
| What the model gave, before any threshold, and the mask made from it | `birefnet/original/`, `birefnet/` |
| Proposed areas for the Studio | `areas/` |
| Whether a second run gives the same mask | `repeat_birefnet.json` |
| The commit, and a checksum for every file | `commit.txt`, `SHA256SUMS.txt` |

`card_memory_mb` counts everything on the first card, not only this program. Take the difference between `before` and `peak`.

## If the card is not used

The runtime falls back to the processor when its libraries do not fit the driver. According to [its documentation](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html), the packages since 1.27 are built for CUDA 13, and older ones for CUDA 12. The first cell shows what the driver supports. If it names CUDA 12, set `ORT` in the first cell to a release before 1.27 and start again in a new session. The result then names that version. Which one Kaggle needs today was not checked here.

`CARD = False` runs everything on the processor. That needs about 6 GB of memory.

## After the run

Please keep the zip unchanged, and pass it on together with its SHA-256. Only then may the documents say that the study ran on a T4.
