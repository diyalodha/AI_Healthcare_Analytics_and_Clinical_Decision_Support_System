# Dataset Documentation

The patient data is synthetic, created by the scripts in `backend/dataset_generator/`. The CSV files are in `datasets/synthetic/` and are not stored in Git because of their size.

Current row counts are in `Database_Validation_Report.md` and `Data_Dictionary.md`.

## Real public datasets

The AI models are trained on real public datasets in `datasets/external/`, not on the synthetic data. `AI_Model_Documentation.md` describes them and how to download them. `Data_Exploration.md` shows what they contain.

## Prescription files

There are three versions, and their prescription IDs do not match each other:

| File | Used for |
|---|---|
| `prescriptions.csv` | Older version; source of `patient_medications_map` only |
| `prescriptions_corrected.csv` | Intermediate version; not used by any loader |
| `prescriptions_with_diagnosis.csv` | Current version; source of `prescriptions` and `prescription_medications` |

Use `prescription_medications` to find the medicines of a prescription. In `prescriptions.csv`, only 6 of 800,000 prescriptions refer to an admission of the same patient.

## Repairs

Three doctors were added after some mapping tables had been loaded. `backend/etl/76_repair_blank_links.py` then filled 622 blank admissions in `patient_diagnoses_map` and 651 blank doctors in `patient_diseases_map`. These rows are marked `Updated_By = 'ETL_76'`.

Some older loaders changed source values, such as diagnosis status and severity, lab status, prediction type and alcohol use. They also left some doctor and admission links blank or wrong. `78_restore_source_values.py` restored the values from the CSV files, and `77_compare_with_source.py` confirmed the result (see `Source_Comparison_Report.md`). The old loaders have not been changed, so run 78 and then 77 after any reload.

Two smaller gaps remain: 420 admissions have no room history, because the original bed assignment is not recorded, and 21 rows of `patient_medications_map` have no doctor.

## Known limitations

- **No medical patterns.** Diseases, vital signs, lab values and admissions were generated at random, independently of each other. For example, blood sugar does not predict type 2 diabetes (AUC 0.498, where 0.5 is chance). Models trained on this data cannot learn real medical relationships.
- **Random medicines.** Medicines and dosages are not based on the diagnosis.
- **Impossible dates.** 266,168 records are dated before the patient was born: 16,280 admissions, 24,451 diagnoses, 181,994 lab results and 43,443 prescriptions. The dates come from the source files and were left unchanged, because the correct dates are not known.
- **Synthetic predictions.** The AI predictions and recommendations in the CSV files are examples, not the output of a trained model. Real model output has `Created_By = 'ML_MODEL'` in the database.
