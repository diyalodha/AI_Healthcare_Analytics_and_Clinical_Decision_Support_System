/*
===========================================================
Project : AI Healthcare Analytics & Clinical Decision
          Support System

File    : 71_Create_Prescription_Medications_Table.sql
Purpose : Create Prescription Medications Table

Description:
Links each prescription to its prescribed medication.
Patient, doctor, diagnosis and date are not repeated here;
obtain them by joining Prescriptions on Prescription_ID.

Source  : datasets/synthetic/prescriptions_with_diagnosis.csv
Loader  : backend/etl/74_load_prescription_medications.py

Important:
The data is synthetic. Medications and dosages were chosen at
random by the generator, not from the diagnosis. Do not use
this table to train or justify treatment recommendations.

Safety:
This script contains no DROP statement. If the table already
exists, CREATE TABLE fails and existing data is unchanged.
===========================================================
*/

USE healthcare_ai_db;

CREATE TABLE prescription_medications (

    Prescription_ID CHAR(36)
        NOT NULL,

    Medication_ID CHAR(36)
        NOT NULL,

    Dosage VARCHAR(50)
        NOT NULL,

    Frequency VARCHAR(50)
        NOT NULL,

    Duration_Days INT
        NOT NULL,

    Route ENUM(
        'Oral',
        'Injection',
        'Inhalation',
        'IV',
        'Topical'
    )
        NOT NULL,

    Medication_Status ENUM(
        'Active',
        'Completed',
        'Discontinued'
    )
        NOT NULL,

    Data_Source ENUM(
        'Synthetic'
    )
        NOT NULL DEFAULT 'Synthetic',

    Created_At TIMESTAMP
        NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (Prescription_ID, Medication_ID),

    KEY idx_rxmed_medication (Medication_ID),

    CONSTRAINT fk_rxmed_prescription
        FOREIGN KEY (Prescription_ID)
        REFERENCES prescriptions (Prescription_ID),

    CONSTRAINT fk_rxmed_medication
        FOREIGN KEY (Medication_ID)
        REFERENCES medications (Medication_ID)
);

DESCRIBE prescription_medications;
