<!-- Converted from the team's approved synopsis (.docx). Source of truth for objectives, gaps and timeline. -->

**RV College of Engineering**

**Experiential Learning**

Artificial Intelligence and Machine Learning - IS353IA

**Synopsis**

**2026-27**


**Title of the Project**

**Design-Aware AI for Jewellery Defect Inspection.**

**Team Details**

|            |                |                 |
|------------|----------------|-----------------|
| **Sl.No.** | **USN**        | **Name**        |
| **01**     | **1RV24CS112** | **Jnanesh J P** |
| **02**     | **1RV25CS409** | **JHENKAR H N** |
| **03**     | **1RV25CS411** | **LIKHITH**     |

**Name : Prof. Sahana D Shejwadkar**

**Designation : Assistant Professor**

**Department : CSE Department**

**Signature**

**CONTENT:**

- **Introduction 3**

- **Problem Definition 3-5**

> 2.1 **Problem Statement**
>
> 2.2 **Background Information (Literature Review)**

- **Objectives 6**

> 3.1 **Primary Objectives**
>
> 3.2 **Secondary Objectives**

- **Research Gaps 7**

- **Expected Outcome 8**

> **1. Introduction**

India is one of the largest jewellery manufacturing centres in the world. The gems and jewellery sector contributes about 7% of the country's GDP and employs over five million people, and India processes more than 90% of the world's cut and polished diamonds by volume.

Jewellery manufacturing in India follows several steps, starting from CAD design and model making, followed by casting, finishing, stone setting, polishing, plating, and finally quality inspection before the jewellery is sent for sale. Among these stages, **stone setting is one of the main sources of defects and rework** because stones of different sizes have to be carefully placed and fixed into the metal.

Common defects include **missing stones, loose or tilted stones, incorrectly positioned stones, damaged or wrongly shaped prongs, and scratches on the surrounding metal**. Even a very small missing stone can make the entire jewellery piece unacceptable and require rework.

Today, jewellery is mainly inspected manually by trained workers using **loupes, special lighting, and reference designs**. Although this method works, it can be affected by **human fatigue, limited inspection speed, and differences between inspectors**.

Automated visual inspection is already widely used in industries such as electronics, where systems can detect missing or misplaced components. However, jewellery is more difficult to inspect because **diamonds and other stones can be very small, look similar, reflect and bend light, and create glare**, while the metal surface is also highly reflective.

Our project aims to develop an **AI-based inspection system specifically for stone-set jewellery**. Instead of simply giving a **defective/not defective** result, the system will identify the defect, locate it, classify its type and severity, and provide useful information for quality analysis and manufacturing decisions.

> **2. Problem Definition**
>
> **2.1. Problem Statement:**

Stone setting is a critical stage in jewellery manufacturing where small stones are manually placed and secured into metal settings. Defects such as **missing stones, misaligned stones, incorrect stone placement, prong or setting defects, and surface scratches** can occur during this process. Current inspection mainly depends on trained inspectors using magnification and reference designs, making the process time-consuming and subject to fatigue and variation between inspectors.

The proposed project aims to develop a **machine-learning-based visual inspection system** that can automatically inspect stone-set jewellery, detect and localise visible defects, verify the expected stone count and placement against the design specification, assess defect severity, and generate a **PASS, REVIEW, REWORK, or REJECT** decision with the option for human review in uncertain cases.

> **2.2. Background Information (Literature Review):**

The literature was reviewed in three related areas: computer vision for gemstones and diamonds, industrial anomaly detection, and inspection of missing or misplaced components in manufacturing. The most relevant studies are summarised in Table 1.

**Table 1: Summary of Literature Survey**

<table>
<colgroup>
<col style="width: 6%" />
<col style="width: 29%" />
<col style="width: 21%" />
<col style="width: 42%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>Sl. No.</strong></th>
<th><strong>Title and Authors</strong></th>
<th><strong>Journal / Conference, Year</strong></th>
<th><strong>Key Learnings</strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>1</td>
<td><p><strong>Automatic Gemstone Classification Using Computer Vision</strong></p>
<p><em>B. H. Y. Chow and C. C. Reyes-Aldasoro</em></p></td>
<td>Minerals (MDPI), Vol. 12, No. 1, 2022</td>
<td>Compared 33 colour and texture feature sets with seven classical classifiers and ResNet models for identifying 68 gemstone types. Random Forest with colour histogram and LBP features reached 69.4% accuracy, higher than three expert gemmologists (42.6–66.9%). The study covers loose stones only.</td>
</tr>
<tr class="even">
<td>2</td>
<td><p><strong>Multimodal Diamond Inclusion Detection and Clarity Grading via Enhanced YOLOv7 with ECA and ASFF Modules</strong></p>
<p><em>X. Huo</em></p></td>
<td>Informatica, Vol. 50, 2026</td>
<td>Detected inclusions inside diamonds with an improved YOLOv7 (91.3% mAP@0.5) and combined the detections with GIA grading rules to assign clarity grades with 86.7% accuracy. Shows that detection followed by rule-based grading gives traceable decisions, but it works only on loose diamonds.</td>
</tr>
<tr class="odd">
<td>3</td>
<td><p><strong>Beyond Dents and Scratches: Logical Constraints in Unsupervised Anomaly Detection and Localization</strong></p>
<p><em>P. Bergmann, K. Batzner, M. Fauser, D. Sattlegger and C. Steger</em></p></td>
<td>International Journal of Computer Vision, Vol. 130, 2022</td>
<td>Introduced the MVTec LOCO AD dataset (3,644 images) and separated structural defects, such as scratches and dents, from logical defects, such as a required part being missing or wrongly placed. A missing stone is a logical defect and needs global context rather than local texture.</td>
</tr>
<tr class="even">
<td>4</td>
<td><p><strong>Towards Total Recall in Industrial Anomaly Detection</strong></p>
<p><em>K. Roth, L. Pemula, J. Zepeda, B. Schölkopf, T. Brox and P. Gehler</em></p></td>
<td>IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR), 2022</td>
<td>Proposed PatchCore, which learns only from defect-free images using a memory bank of image patch features and reaches up to 99.6% image-level AUROC on MVTec AD. A strong baseline for surface defects when defective samples are scarce.</td>
</tr>
<tr class="odd">
<td>5</td>
<td><p><strong>Beyond Academic Benchmarks: Critical Analysis and Best Practices for Visual Industrial Anomaly Detection</strong></p>
<p><em>A. Baitieva, Y. Bouaouni, A. Briot, D. Ameln, S. Khalfaoui and S. Akcay</em></p></td>
<td>arXiv preprint 2503.23451, 2025</td>
<td>Showed that results on the MVTec AD benchmark are saturated, while the average image AUROC of PatchCore fell from about 91.6% to 74.4% under simulated lighting and camera changes. Recommends industry-oriented metrics and evaluation free of data leakage.</td>
</tr>
<tr class="even">
<td>6</td>
<td><p><strong>Automatic Defect Detection of Fasteners on the Catenary Support Device Using Deep Convolutional Neural Network</strong></p>
<p><em>J. Chen, Z. Liu, H. Wang, A. Núñez and Z. Han</em></p></td>
<td>IEEE Transactions on Instrumentation and Measurement, Vol. 67, 2018</td>
<td>Used cascaded CNNs that first locate small fasteners in railway inspection images and then classify the condition of each one, including missing fasteners. Supports a two-stage approach in which each stone is located first and then checked.</td>
</tr>
<tr class="odd">
<td>7</td>
<td><p><strong>Slicing Aided Hyper Inference and Fine-tuning for Small Object Detection</strong></p>
<p><em>F. C. Akyon, S. O. Altinuc and A. Temizel</em></p></td>
<td>IEEE International Conference on Image Processing (ICIP), 2022</td>
<td>Dividing high-resolution images into overlapping slices improved small-object detection by 5–7 AP, and by up to 14.5 AP when combined with slice-based fine-tuning. Directly useful for detecting very small side stones in pavé and halo designs.</td>
</tr>
<tr class="even">
<td>8</td>
<td><p><strong>Learning from synthesized data for quality assurance in open-source microcontroller manufacturing</strong></p>
<p><em>Z. Song and A. A. R. M. Abu Ebayyeh</em></p></td>
<td>Measurement (Elsevier), Vol. 253, 2025</td>
<td>Reached 97.4% mAP for component detection and 91.4% accuracy for misalignment classification on microcontroller boards. Real boards with missing parts were hard to obtain, so missing-part images were synthesised, a data problem shared by jewellery inspection.</td>
</tr>
<tr class="odd">
<td>9</td>
<td><p><strong>Automated assembly quality inspection by deep learning with 2D and 3D synthetic CAD data</strong></p>
<p><em>X. Zhu, P. Mårtensson, L. Hanson, M. Björkman and A. Maki</em></p></td>
<td>Journal of Intelligent Manufacturing, Vol. 36, 2025</td>
<td>Generated training data from CAD models to check whether parts were assembled correctly, reducing manual data collection, and found 2D images more practical than 3D point clouds for industrial use. Supports using design data as the reference for inspection.</td>
</tr>
<tr class="even">
<td>10</td>
<td><p><strong>Synthetic Training Data in AI-Driven Quality Inspection: The Significance of Camera, Lighting, and Noise Parameters</strong></p>
<p><em>D. Schraml and G. Notni</em></p></td>
<td>Sensors (MDPI), Vol. 24, 2024</td>
<td>Found that changes in camera position and lighting affect inspection accuracy more than image noise, and that most remaining errors were the smallest defects under poor lighting. Supports a controlled imaging setup and testing under different lighting conditions.</td>
</tr>
</tbody>
</table>

These studies show that the techniques required for this project, such as small-object detection, one-class anomaly detection, and design-based inspection, are available individually, but they have not been combined and evaluated for stone-set jewellery.

> **3. Objectives**
>
> **3.1. Primary Objectives:**

1.  To **construct an annotated dataset** of stone-set jewellery covering multiple designs, lighting conditions, viewing angles, acceptable pieces, and controlled defects.

2.  To perform **data cleansing, preprocessing, and comprehensive EDA** on jewellery images and extracted stone-level features.

3.  To develop an AI-based system to **detect and localise stones, empty settings, and visible jewellery defects**.

4.  To **verify stone count and placement against the expected design specification** and identify missing or misaligned stones.

5.  To implement **defect severity scoring and quality decisions** with PASS, REVIEW, REWORK, or REJECT outcomes, including human review for uncertain cases.

6.  To **evaluate multiple AI/ML approaches and develop a GUI** for inspection results, defect analytics, inspection history, and batch-level quality analysis.

> **3.2. Secondary Objectives:**

1.  To develop a **design specification database** containing expected stone count, size, position, and positional tolerances for different jewellery designs.

2.  To extract **per-stone geometric and visual features** such as position, size, spacing, contrast, glare, and zone information for detailed defect analysis.

3.  To incorporate **one-class anomaly detection** for identifying surface and setting defects that may not be explicitly included in the labelled defect classes.

4.  To analyse **defect severity and uncertainty** and route ambiguous or low-confidence cases for human review.

5.  To maintain **inspection records and batch-level defect analytics**, including defect frequency, design-wise distribution, and position-wise defect patterns.

6.  To evaluate the system under **different jewellery designs, lighting conditions, and viewing conditions** to study its robustness and generalisation capability.

> **4. Research Gaps**

Missing-component detection, surface defect detection, and one-class anomaly detection are well established in electronics and general manufacturing. To the best of our knowledge, the following gaps remain for stone-set jewellery.

**Gap 1: No public dataset for stone-setting defects.**

No public image dataset of stone-setting defects in finished jewellery was found. Industrial datasets such as MVTec AD, MVTec LOCO AD, VisA, and MPDD contain consumer goods, circuit boards, and metal parts, but no set gemstone jewellery. Because jewellery designs are commercially sensitive, such data is rarely shared. **Our contribution:** an annotated multi-design dataset with a documented capture and labelling process.

**Gap 2: Existing gemstone research covers loose stones, not set stones.**

Published vision work on gemstones and diamonds studies loose stones, such as gemstone type classification and diamond inclusion grading. Stones already set in a finished piece, where they are small, identical, and surrounded by reflective metal, have no published inspection method or evaluation. Commercial systems are advertised, but their methods are not published. **Our contribution:** a complete inspection system for finished stone-set jewellery.

**Gap 3: The design specification is not used as the inspection reference.**

Logical anomaly detection methods learn what a correct product looks like from many defect-free images of that product, but jewellery is made in many designs and small batches. Every piece, however, comes from a CAD design that already defines the expected number, size, and layout of stones, and this has not been used as the inspection reference for jewellery. **Our contribution:** stone count and placement checked against a stored specification for each design.

**Gap 4: Missing stones are hard to detect under jewellery optics.**

Missing parts are usually found as the absence of an expected object, which is difficult for detectors and anomaly models, and accuracy drops further when lighting or camera position changes. Jewellery adds tiny stones, metal glare, and bright facet reflections that can look like empty settings. **Our contribution:** empty settings detected as a separate class, slice-based detection for small stones, and accuracy measured by stone size, design, and lighting.

**Gap 5: Inspection decisions ignore severity, rework, and human review.**

Most inspection systems give a binary good or defective result, although most setting defects can be reworked and a missing centre stone is far more serious than a missing side stone. Decisions that combine defect type, location, and severity, and send low-confidence cases to an inspector, are rarely reported. **Our contribution:** a severity score and a PASS, REVIEW, REWORK, or REJECT decision with human review for uncertain cases.

TIME LINE :

The project will be completed over **16 weeks**. During Weeks 1–2, the team will focus on literature review, problem finalisation, imaging setup, and defining the jewellery design specifications. Weeks 3–5 will be used for jewellery image collection, controlled defect creation, dataset annotation, and quality checking. During Weeks 6–7, data cleansing, preprocessing, feature extraction, and exploratory data analysis will be carried out. Weeks 8–10 will focus on developing baseline and AI/ML models and comparing their performance. In Weeks 11–12, the team will implement design comparison, anomaly detection, severity scoring, and the final decision module. Weeks 13–14 will be dedicated to developing the GUI, database, batch analytics, and reporting system. Finally, Weeks 15–16 will cover robustness testing, error analysis, final validation, documentation, and presentation preparation.

**EXPECTED OUTCOME :**

- Creation of an **annotated stone-set jewellery defect dataset**.

- Automatic **detection and localisation of jewellery defects** such as missing stones and surface/setting defects.

- **Verification of stone count and placement** according to the specified jewellery design.

- Generation of **defect severity scores and PASS, REVIEW, REWORK, or REJECT decisions**.

- Comparative evaluation of **different AI/ML models** using appropriate performance metrics.

- Analysis of model performance across **different stone sizes, jewellery designs, and lighting conditions**.

- Development of a **GUI for inspection, defect visualisation, inspection history, and batch-level quality analytics**.
