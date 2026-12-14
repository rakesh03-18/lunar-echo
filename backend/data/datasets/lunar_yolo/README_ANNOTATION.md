# LUNAR ECHO YOLO Dataset & Human Verification Workflow

1. Download authentic lunar images from:
   - NASA LROC PDS: https://pds.lroc.im-ldi.com/data
   - NASA LOLA DEM: https://imbrium.mit.edu/
   - ISRO PRADAN (Chandrayaan-2 OHRC/TMC-2): https://pradan.issdc.gov.in/
2. Annotate Crater, Boulder, Rock, and Surface Hazard boxes in CVAT (https://www.cvat.ai) or LabelImg.
   - Optional Gemini preliminary proposals saved in `gemini_preannotations_unverified/` MUST be reviewed and corrected by a human before importing.
3. Export verified annotations as CVAT XML 1.1 or YOLO 1.1 (`images/` + `labels/*.txt`).
4. Run dataset preparation & validation before training `backend/data/models/lunar_hazards_yolo.pt`.
