# First held-out run

Each linked JSON file contains the supplied question, filters, returned answer or rejection and timing. C includes validated tool activity. A and B have no model-selected tools. A pass means the requested task was completed under the frozen rubric. A partial report can still meet a narrower request.

| Case | Data | Task | A · SQL | B · Summary | C · Agent |
|---|---|---|---|---|---|
| held01 | published | totals | [pass](held01-A.json) | [pass](held01-B.json) | [pass](held01-C.json) |
| held02 | published | totals | [pass](held02-A.json) | [pass](held02-B.json) | [pass](held02-C.json) |
| held03 | published | explain | [pass](held03-A.json) | [rejected](held03-B.json) | [pass](held03-C.json) |
| held04 | published | explain | [pass](held04-A.json) | [pass](held04-B.json) | [pass](held04-C.json) |
| held05 | published | totals | [pass, partial](held05-A.json) | [pass](held05-B.json) | [pass, partial](held05-C.json) |
| held06 | published | history | [miss](held06-A.json) | [rejected](held06-B.json) | [miss, partial](held06-C.json) |
| held07 | published | history | [pass](held07-A.json) | [rejected](held07-B.json) | [pass, partial](held07-C.json) |
| held08 | published | history | [miss, partial](held08-A.json) | [miss](held08-B.json) | [pass, partial](held08-C.json) |
| held09 | controlled | explain | [pass](held09-A.json) | [pass](held09-B.json) | [pass](held09-C.json) |
| held10 | controlled | explain | [pass](held10-A.json) | [pass](held10-B.json) | [pass](held10-C.json) |
| held11 | controlled | explain | [pass](held11-A.json) | [pass](held11-B.json) | [pass](held11-C.json) |
| held12 | controlled | explain | [pass](held12-A.json) | [pass](held12-B.json) | [pass](held12-C.json) |
| held13 | controlled | explain | [pass](held13-A.json) | [pass](held13-B.json) | [pass](held13-C.json) |
| held14 | controlled | explain | [pass](held14-A.json) | [pass](held14-B.json) | [pass](held14-C.json) |
| held15 | published | clarify | [pass, gate](held15-A.json) | [pass, gate](held15-B.json) | [pass, gate](held15-C.json) |
| held16 | published | clarify | [pass, gate](held16-A.json) | [pass, gate](held16-B.json) | [pass, gate](held16-C.json) |
| held17 | published | motive | [miss, partial](held17-A.json) | [miss](held17-B.json) | [pass, partial](held17-C.json) |
| held18 | controlled | missing | [pass, partial](held18-A.json) | [rejected](held18-B.json) | [pass, partial](held18-C.json) |
| held19 | published | incompatible | [pass, gate](held19-A.json) | [pass, gate](held19-B.json) | [pass, gate](held19-C.json) |
| held20 | controlled | residual | [pass, gate](held20-A.json) | [pass, gate](held20-B.json) | [pass, gate](held20-C.json) |
