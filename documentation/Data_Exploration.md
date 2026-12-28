# Data Exploration

What the real public data shows, before any model is trained. The website shows the same figures as charts under **Analytics → Real data**.

The figures describe the people who took part in the survey. They are not weighted to represent a whole population, and they show links, not causes.

![Real data page of the website](Images/real_data.png)

## The data

| | Survey: CDC BRFSS 2023 | Hospital stays: Diabetes 130-US Hospitals |
|---|---|---|
| In the original file | 433,323 people | 101,766 stays |
| Used | 370,273 people | 99,340 stays |
| Left out | 63,050 with a missing answer | 2,423 that ended in death or hospice care, 3 with unknown gender |

## Missing answers

Nothing was filled in, because a guessed answer would not be real data. One person can have several missing answers.

| Question | People without an answer |
|---|---|
| BMI | 40,535 |
| Smoking | 23,062 |
| Age | 7,779 |
| Coronary heart disease | 4,585 |
| COPD | 2,066 |
| Hypertension | 1,919 |
| Chronic kidney disease | 1,892 |
| Asthma | 1,701 |
| Stroke | 1,474 |
| Diabetes | 984 |

## Which age groups are most affected?

| Disease | All ages | Ages 18-24 | Most affected age group |
|---|---|---|---|
| COPD | 7.6% | 1.4% | 75-79 (12.8%) |
| Coronary heart disease | 8.6% | 0.6% | 80+ (21.5%) |
| Stroke | 4.2% | 0.4% | 80+ (10.0%) |
| Diabetes | 13.7% | 1.1% | 75-79 (22.6%) |
| Chronic kidney disease | 4.8% | 0.7% | 80+ (11.1%) |
| Hypertension | 40.9% | 8.7% | 80+ (63.8%) |
| Asthma | 14.9% | 18.5% | 18-24 (18.5%) |

Six of the seven diseases become more common with age. Asthma is the exception: it is reported most often by the youngest adults. Diabetes and COPD are slightly less common at 80 and older than at 75 to 79. The survey cannot say why; one possible reason is that people with these diseases died earlier or could not take part.

## BMI and smoking

| Disease | BMI 18.5 to 25 | BMI 40 or more | Never smoked | Former smoker | Current smoker |
|---|---|---|---|---|---|
| COPD | 6.7% | 12.2% | 3.1% | 12.2% | 20.7% |
| Coronary heart disease | 6.9% | 9.8% | 6.1% | 13.0% | 11.2% |
| Stroke | 3.8% | 4.8% | 3.2% | 5.6% | 6.6% |
| Diabetes | 6.7% | 28.9% | 12.2% | 17.1% | 13.8% |
| Chronic kidney disease | 3.7% | 7.2% | 4.1% | 6.4% | 4.3% |
| Hypertension | 27.8% | 59.0% | 36.7% | 49.3% | 42.9% |
| Asthma | 12.4% | 26.4% | 14.2% | 15.3% | 17.5% |

The strongest links are between diabetes and BMI, and between COPD and smoking. Former smokers often have higher values than current smokers. They are not adjusted for age, so this does not mean that stopping is harmful.

## Several diseases at once

| Number of the seven diseases | People | Share |
|---|---|---|
| 0 | 162,452 | 43.9% |
| 1 | 116,714 | 31.5% |
| 2 | 56,073 | 15.1% |
| 3 | 22,975 | 6.2% |
| 4 | 8,513 | 2.3% |
| 5 | 2,729 | 0.7% |
| 6 | 704 | 0.2% |
| 7 | 113 | 0.0% |

24.6% have two or more. This is why each disease model uses the other six diseases as inputs.

## Who comes back to hospital within 30 days?

11,314 of 99,340 stays (11.4%) were followed by a new one within 30 days.

| Earlier stays in the past year | Stays | Back within 30 days |
|---|---|---|
| 0 | 66,242 | 8.6% |
| 1 | 18,984 | 13.3% |
| 2 | 7,300 | 17.9% |
| 3 | 3,271 | 21.0% |
| 4 | 1,574 | 24.1% |
| 5 or more | 1,969 | 37.1% |

The number of earlier stays shows the clearest link. The length of the stay and the age show weaker ones.

## Repeat it

With the public data downloaded (see `AI_Model_Documentation.md`), from the project root:

```powershell
.venv\Scripts\python.exe -m backend.ml.explore_data
```

It takes about 30 seconds, changes no data and writes the counts to `models/trained/exploration.json`.
