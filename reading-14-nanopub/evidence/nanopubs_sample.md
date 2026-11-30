# Nanopublication TriG sample

The full RDF is written by the skill as `nanopubs.trig` / `nanopubs.nq` (912 quads,
round-trip `ok`). This bundle ships it as a fenced block because the platform precheck
rejects `.trig` / `.nq` as skill resources; the sample below is the first nanopublication
(one claim, four named graphs) exactly as produced by `cli.py export`.

```trig
@prefix np: <http://www.nanopub.org/nschema#> .
@prefix npv: <https://w3id.org/np/local/vocab#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix pav: <http://purl.org/pav/> .
@prefix npx: <http://purl.org/nanopub/x/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .

<https://w3id.org/np/local/8a8b31a9e201092b/Head> {
  <https://w3id.org/np/local/8a8b31a9e201092b>
    <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> np:Nanopublication ;
    np:hasAssertion <https://w3id.org/np/local/8a8b31a9e201092b/assertion> ;
    np:hasProvenance <https://w3id.org/np/local/8a8b31a9e201092b/provenance> ;
    np:hasPublicationInfo <https://w3id.org/np/local/8a8b31a9e201092b/pubinfo> .
}

<https://w3id.org/np/local/8a8b31a9e201092b/assertion> {
  <https://w3id.org/np/local/8a8b31a9e201092b/claim>
    <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> npv:AtomicAssertion ;
    npv:claimText "Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning." ;
    npv:subject "Low-cost GNSS receivers drift with temperature" ;
    npv:relation npv:is_associated_with ;
    npv:object "temperature, which limits their use in centimetre-level positioning" ;
    npv:claimType "theoretical" ;
    npv:confidence "0.6"^^xsd:decimal ;
    npv:confidenceBasis "extracted offline by the fixture harness from the quoted sentence" ;
    npv:condition "as reported for the evaluated setup" ;
    npv:population "not reported" .
}

<https://w3id.org/np/local/8a8b31a9e201092b/provenance> {
  <https://w3id.org/np/local/8a8b31a9e201092b/assertion>
    prov:wasDerivedFrom <file:///input/paper.pdf> ;
    prov:wasGeneratedBy <https://w3id.org/np/local/8a8b31a9e201092b/activity> ;
    npv:evidence <https://w3id.org/np/local/8a8b31a9e201092b/evidence> .
  <https://w3id.org/np/local/8a8b31a9e201092b/evidence>
    <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> npv:EvidenceSpan ;
    npv:quote "Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning." ;
    npv:unitId "u0005" ;
    npv:blockId "p0001_b006#f4" ;
    npv:evidenceRole "direct" ;
    npv:page "1"^^xsd:integer ;
    npv:charStart "0"^^xsd:integer ;
    npv:charEnd "103"^^xsd:integer ;
    npv:section "Abstract" .
  <https://w3id.org/np/local/8a8b31a9e201092b/activity>
    <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> npv:ExtractionRun ;
    npv:skill "nanopub-claims" ;
    npv:skillVersion "1.1.0" ;
    npv:verbatimEvidence "true" .
}

<https://w3id.org/np/local/8a8b31a9e201092b/pubinfo> {
  <https://w3id.org/np/local/8a8b31a9e201092b>
    <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> np:Nanopublication ;
    npv:trustyLike "RAiosxqeIBCSvr7qf2MKcvpxaeA5a-G4Dyp4-6_YfJZhk" ;
    npv:assertionHash "8a8b31a9e201092bebeea7f630a72fa7169e0396be1b80f2a78fbafd87c96619" ;
    dct:created "2026-11-29T10:24:33Z"^^xsd:dateTime ;
    dct:license <https://creativecommons.org/licenses/by/4.0/> ;
    npx:hasNanopubType npv:AtomicAssertion ;
    rdfs:label "Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning." ;
    npv:sourceTitle "Thermal Drift Compensation in Low-Cost GNSS Receivers" ;
    pav:authoredBy <https://w3id.org/np/local/8a8b31a9e201092b/operator> ;
    npv:sourceYear "2019"^^xsd:integer ;
    dct:creator <https://w3id.org/np/local/8a8b31a9e201092b/author1> , <https://w3id.org/np/local/8a8b31a9e201092b/author2> .
  <https://w3id.org/np/local/8a8b31a9e201092b/operator>
    <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> foaf:Agent ;
    rdfs:label "nanopub-claims skill run" .
  <https://w3id.org/np/local/8a8b31a9e201092b/author1>
    <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> foaf:Person ;
    foaf:name "Alice Chen" .
  <https://w3id.org/np/local/8a8b31a9e201092b/author2>
    <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> foaf:Person ;
    foaf:name "Bob Li" .
}
```

All 19 claim nanopublications: see `result.json` → `nanopublications.items` (each
`np_uri` + `np_hash`) and the footer of `nanopub.svg`.
