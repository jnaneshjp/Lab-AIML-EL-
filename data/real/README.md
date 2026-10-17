# data/real — StoneSet-Real (team-captured photos; data source "real")

Folder layout (photos are gitignored — back them up separately):

```
data/real/
  raw/<session>/P{piece}_S{state}_L{light}_V{view}_R{rep}.jpg   + capture_metadata.csv (from the capture app)
  annotations/      Label Studio / COCO / YOLO exports and pre-label JSON
  pieces.csv        one row per physical piece (copy pieces_template.csv)
  defect_log.csv    one row per defect per state (copy defect_log_template.csv)
```

See docs/CAPTURE_PROTOCOL.md and docs/ANNOTATION_GUIDE.md. When photos and annotations exist, run Phase R.
