# variant_agent

**What it does:** variant_agent is an AI agent that takes an rsID as input, queries ClinVar and
gnomAD with the rsID, and writes an evidence-based summary using only what those sources returned.

**How it works:** two plain lookup tools (`variant_tools.py`) plus a LangChain agent
(`variant_agent.py`). The agent decides which tools to call, reads the results, and writes the
summary. Each run prints every step, so you can see the agent's decisions, not just its answer.

**How it was built:** the code was written with the help of Claude (Anthropic). I helped design/refine the
prompt and tool descriptions, tested the agent on edge cases, evaluated its outputs, and decided
on the fixes described below.

## Testing

Tested four variants:

| rsID | What it tests | What was found |
|---|---|---|
| rs80357906 (BRCA1) | Known pathogenic variant | The agent described BRCA1 as "dominant, highly penetrant," which no tool returned. The prompt was made more restrictive: *"Do not add background facts about the gene unless a tool returned them."* It now says "The tools returned no penetrance, phenotype, or functional data." |
| rs80357907 (BRCA1) | ClinVar returns a record but gnomAD does not | The agent reports the missing gnomAD data and does not guess a frequency. |
| rs1801133 (MTHFR) | Common variant | Revealed a flaw in the ClinVar query (see below). |
| rs999999999999 | Nonexistent rsID | The agent reports that neither ClinVar nor gnomAD returned a record and does not invent anything. |

### The rs1801133 fix

The ClinVar search treated the rsID as free text, so it returned 4 records for rs1801133: the
actual variant (MTHFR c.665C>T) plus records for CPS1 and two other MTHFR variants that only
mentioned the rsID. The agent then reasoned about the wrong variants.

The `clinvar_lookup` was modified to keep only records whose dbSNP cross-reference (`variation_xrefs`,
`db_source: dbSNP`) exactly matches the rs number. It now returns 1 record and reports
`"skipped_non_matching": 3`, so the agent can say how many records were dropped.

### Testing an AI agent

The summary wording changes from run to run even when the data does not, because the model's
output varies. The tools are tested for exact output, and the summaries are tested for the right facts
(for example, "Pathogenic" for rs80357906, no mention of CPS1 for rs1801133) rather than exact
wording.

## Installation

```bash
git clone https://github.com/tleppertbio/variant_agent.git
cd variant_agent
python3 -m venv .venv
source .venv/bin/activate
pip install requests langchain langgraph langchain-anthropic
```

## API key

1. Create an API key at console.anthropic.com. Never commit it anywhere.
2. Add a small amount of credit under Plans & Billing in the Console. API usage is billed
   separately from a Claude.ai subscription. Each run of this agent uses a small amount of credit.

## Usage

```bash
export ANTHROPIC_API_KEY="paste-your-key-here"
python3 variant_agent.py rs80357906 > rs80357906.out.txt 2>&1
```

To test the lookup tools alone, without the AI or an API key:

```bash
python3 variant_tools.py rs80357906
```

## Example output (rs1801133)

```
[agent decides] call clinvar({'rsid': 'rs1801133'})
[agent decides] call gnomad({'rsid': 'rs1801133'})
[tool returns]  clinvar: {"rsid": "rs1801133", "found": true, "records": [{"clinvar_id": "3520", "title": "NM_005957.5(MTHFR):c.665C>T (p.Ala222Val)", "classification": "drug response", ...}], "skipped_non_matching": 3}...
[tool returns]  gnomad: {"rsid": "rs1801133", "found": true, "variant_id": "1-11796321-G-A", "exome_af": 0.3227, "genome_af": 0.2752, ...}...

[final summary]
rs1801133 (NM_005957.5:c.665C>T, p.Ala222Val), gene MTHFR
ClinVar: One matching record (ID 3520). Classification is "drug response," reviewed by an
expert panel, last evaluated 2021-03-24. Three non-matching records were skipped.
gnomAD v4: Exomes AF 0.323; Genomes AF 0.275.
Consistency: The variant is common in gnomAD, which fits its "drug response" label and does
not support a rare severe disease classification.
This is a research summary, not medical advice.
```

## Limitations

- Looks up variants by rsID only, not by genomic coordinates or HGVS.
- Uses gnomAD v4. A "not found" result can mean the variant is absent or not indexed under that rsID.
- This is a learning project and research summary tool, not medical advice.
