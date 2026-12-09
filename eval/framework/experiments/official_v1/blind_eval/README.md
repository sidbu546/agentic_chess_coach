# Official v1 blind B/C evaluation (n=24)

Systems are blinded. **Do not open `sealed_key.json` until scoring is locked.**

## Launch

```bash
cd eval/framework/experiments/official_v1/blind_eval
python3 -m http.server 8767
```

Open:

```text
http://127.0.0.1:8767/rater.html?data=blind_packet.json&rater=jeet
```

Requires chess service on `:8064` for live Stockfish.

Items: 23. Detailed claim subset: 8 nested ids in packet metadata.
FINAL_TEST feedback is learning_eligible=false.
