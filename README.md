# VaxCT-SEA: Interactive Web Portal for Vaccine Clinical Trials (SEA-CDM + VO/OAE)

**VaxCT-SEA** is a lightweight Python (Flask) web portal that integrates 9,147 vaccine-related clinical trials from ClinicalTrials.gov (AACT) into the **SEA-CDM v1.4** common data model, grounded with the **Vaccine Ontology (VO)** and **Ontology of Adverse Events (OAE)**.

It provides four interactive study-level workspaces (designed to run standalone or embed into VaxCT's `study_detail.php`):
1. **SEA-CDM Data Flow & Tables**: Interactive SEA-CDM v1.4 schema diagram with per-entity record counts and linked tables.
2. **Query Related Trials (VO)**: Exact VO matching vs. ontology-based query expansion (`subClassOf`, `has_role`).
3. **Adverse Events**: Study-level reported AEs alongside real-time context-aware predicted AEs.
4. **Design Recommendation**: Real-time ontology-aware kNN (`OntSim`) clinical trial design recommendation with supporting historical neighbor trials.

No MySQL/Neo4j database and no GPU are required; all queries and predictions run in real time on CPU.

---

## Quick Start

### 1. Clone the repository
```bash
git clone https://github.com/zhujiadongok/vaxct-sea.git
cd vaxct-sea
```

### 2. Install Python dependencies (Python 3.10+)
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Download the data & model bundle
Download **`vaxct_sea_data.zip`** from the [GitHub Releases](../../releases) page and unzip it directly into the repository root (`vaxct-sea/`), so that the following folders exist:
- `SEA-CDM AACT vaccine remapped/v1.4/`
- `SEA-CDM AACT vaccine remapped/research_factors/vo_mapping/FOR_ADVISOR/vo.owl`
- `osean_kg/ckpts/sea_ml_v14/`
- `osean_kg/ontologies/oae_merged.owl`

### 4. Run the portal
- **Windows (PowerShell)**:
  ```powershell
  .\run_portal.ps1
  ```
- **Linux / macOS**:
  ```bash
  bash run_portal.sh
  ```
Then open **http://127.0.0.1:8080** in your browser. *(First startup indexes the CSV tables in memory for ~30–60 seconds; subsequent requests are sub-second.)*

---

## Integrating with VaxCT (`study_detail.php`)
1. Run the Flask service on `127.0.0.1:8080` behind an Apache/Nginx reverse proxy (e.g., `/vaxct-sea/`).
2. Embed the study workspace inside `study_detail.php`:
```html
<iframe
  src="/vaxct-sea/?view=study&nct=<?php echo urlencode($nct_id); ?>"
  style="width:100%; height:1100px; border:0;"
></iframe>
```
