"""
variant_tools.py - plain Python lookups for one genetic variant.

These are the "tools" our agent will use later. They are ordinary
functions: no AI here. Each one takes a dbSNP rsID (e.g. rs80357906),
calls a free public web API, and returns a small dictionary.

  clinvar_lookup(rsid) -> ClinVar classification(s) for the variant
  gnomad_lookup(rsid)  -> population allele frequency from gnomAD

Run directly to test:
    python variant_tools.py rs80357906
"""

import sys
import json
import requests

TIMEOUT = 30  # seconds to wait for a web API before giving up

# --------------------------------------------------------------------------
# ClinVar (NCBI E-utilities)
# Step 1: esearch finds ClinVar record IDs that mention the rsID.
# Step 2: esummary fetches a short summary of each record.
# --------------------------------------------------------------------------
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def clinvar_lookup(rsid, max_records=20):
    search = requests.get(
        f"{EUTILS}/esearch.fcgi",
        params={"db": "clinvar", "term": rsid, "retmode": "json",
                "retmax": max_records},
        timeout=TIMEOUT,
    )
    search.raise_for_status()
    ids = search.json()["esearchresult"]["idlist"]
    if not ids:
        return {"rsid": rsid, "found": False, "records": []}

    summary = requests.get(
        f"{EUTILS}/esummary.fcgi",
        params={"db": "clinvar", "id": ",".join(ids), "retmode": "json"},
        timeout=TIMEOUT,
    )
    summary.raise_for_status()
    result = summary.json()["result"]

    rs_number = rsid.lower().removeprefix("rs")
    
    records = []
    skipped = [] # Keep track of rejects
    for vid in result.get("uids", []):
        rec = result[vid]

        # collect every dbSNP db_id listed in this record's cross-reference
        dbsnp_ids = [
            xref.get("db_id")
            for vset in rec.get("variation_set", [])
            for xref in vset.get("variation_xrefs", [])
            if xref.get("db_source") == "dbSNP"
            ]

        # skip records that only mention the rsID but are a different variant
        if rs_number not in dbsnp_ids:
            skipped.append({"clinvar_id": vid, "title": rec.get("title"), "dbsnp_ids": dbsnp_ids})
            continue
        
        # print(json.dumps(rec, indent=2))
        # Newer ClinVar summaries use "germline_classification";
        # older ones used "clinical_significance". Handle either.
        cls = rec.get("germline_classification") or rec.get("clinical_significance") or {}
        records.append({
            "clinvar_id": vid,
            "title": rec.get("title"),
            "classification": cls.get("description"),
            "review_status": cls.get("review_status"),
            "last_evaluated": cls.get("last_evaluated"),
            "genes": [g.get("symbol") for g in rec.get("genes", [])],
        })
    return {"rsid": rsid, "found": bool(records), "records": records, "skipped_non_matching": len(skipped)} # tell the agent how many were dropped 


# --------------------------------------------------------------------------
# gnomAD (GraphQL API)
# GraphQL means we send one query describing exactly the fields we want.
# ac = allele count, an = allele number (chromosomes checked), af = ac/an.
# --------------------------------------------------------------------------
GNOMAD_URL = "https://gnomad.broadinstitute.org/api"

GNOMAD_QUERY = """
query VariantByRsid($rsid: String!, $dataset: DatasetId!) {
  variant(rsid: $rsid, dataset: $dataset) {
    variant_id
    chrom
    pos
    ref
    alt
    exome  { ac an af }
    genome { ac an af }
  }
}
"""


def gnomad_lookup(rsid, dataset="gnomad_r4"):
    resp = requests.post(
        GNOMAD_URL,
        json={"query": GNOMAD_QUERY,
              "variables": {"rsid": rsid, "dataset": dataset}},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    body = resp.json()

    # GraphQL reports problems in an "errors" list rather than an HTTP error.
    if body.get("errors"):
        return {"rsid": rsid, "found": False,
                "error": "; ".join(e.get("message", "") for e in body["errors"])}

    v = (body.get("data") or {}).get("variant")
    if not v:
        return {"rsid": rsid, "found": False}

    return {
        "rsid": rsid,
        "found": True,
        "dataset": dataset,
        "variant_id": v["variant_id"],          # chrom-pos-ref-alt, GRCh38
        "exome_af": (v.get("exome") or {}).get("af"),
        "genome_af": (v.get("genome") or {}).get("af"),
        "exome_ac_an": [(v.get("exome") or {}).get("ac"), (v.get("exome") or {}).get("an")],
        "genome_ac_an": [(v.get("genome") or {}).get("ac"), (v.get("genome") or {}).get("an")],
    }


# --------------------------------------------------------------------------
# Quick manual test
# --------------------------------------------------------------------------
if __name__ == "__main__":
    rsid = sys.argv[1] if len(sys.argv) > 1 else "rs80357906"
    print("=== ClinVar ===")
    print(json.dumps(clinvar_lookup(rsid), indent=2))
    print("\n=== gnomAD ===")
    print(json.dumps(gnomad_lookup(rsid), indent=2))
