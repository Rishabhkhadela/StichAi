# Private Colab smoke run

Open Colab, upload notebooks/stitchai_phase13_2_colab.ipynb and select a GPU runtime. Use a private, clean session. There is no need to mount a drive or share credentials. Free accelerator allocation is not guaranteed.

Run the first two code cells to validate GPU 0 and imports. Missing packages alone are requested. Review MODEL_LICENSES.md before running the explicit 6.94 GB download cell. Run load, compiler and the seed 42 milestone in order. The model revision and FP16 settings match the Kaggle notebook. Stop if the milestone fails. Keep the JSONL from /content.

After smoke, run the download cell directly to save the first checkpoint or use the Files pane. The optional alternatives and image-to-image cells add to the same ZIP before final download. Run All includes the optional cells. Permit multiple downloads if prompted. Keep all three files together and return them privately before the runtime is recycled. No notebook server, credentials, GPU subscription or independent cohort access is required. The notebook has not been run on Colab here.
