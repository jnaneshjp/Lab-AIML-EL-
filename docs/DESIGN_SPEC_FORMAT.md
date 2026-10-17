# Design specification format (S1)

A design specification is the inspection **reference**: it says how many stones a design has,
where each one sits, how big it is, what colour it is, how important it is (role) and how much
deviation is acceptable (tolerances). It is validated by `jewelinspect.designs.spec_io.validate_spec`
and stored per design as:

```
data/designs/<design_id>/
    spec.json        # the specification (schema below), validated on save
    golden_L1.jpg    # defect-free reference image in the canonical frame
    zones.png        # zone label mask in the canonical frame (values below)
```

The SQLite `designs` table mirrors these files (Phase 9). Every edit bumps `version`, and every
inspection stores the version it used.

## Coordinate frame
- The **design frame** is a square canonical image of `canonical_size` × `canonical_size` pixels
  (1024 for all synthetic designs). x points right, y points down, (0, 0) is the top-left pixel.
- Slot positions `x`, `y` and `diameter` are in design-frame pixels.
- `mm_per_px` (optional) converts design pixels to millimetres. For JewelSynth the frame is 40 mm
  wide, so `mm_per_px = 0.0390625`.
- Tolerances are **fractions of the slot diameter**, so they stay valid when the image scale changes.

## `spec.json` fields

| Field | Type | Meaning |
|---|---|---|
| `design_id` | str | Unique id, e.g. `HALO-01` |
| `name`, `family`, `category` | str | Human-readable name; family (e.g. `halo`); category (`ring`, `pendant`, `earring`, `bracelet`) |
| `version` | int ≥ 1 | Incremented on every edit |
| `source` | `synthetic-cad` \| `golden-image` \| `cad-import` | Where the spec came from |
| `canonical_size` | int | Size of the design frame in px |
| `mm_per_px` | float or null | Physical scale of the design frame |
| `symmetry_order` | int ≥ 1 | Rotational symmetry of the slot layout (roles and sizes included, colours ignored). Registration tries `symmetry_order` rotations and flags ambiguity. |
| `metal` | str | Default finish: `yellow_gold`, `rose_gold`, `white_gold`, `oxidised_silver` |
| `golden_images` | list[str] | File names of defect-free reference images |
| `zone_mask` | str | File name of the zone mask (`zones.png`) |
| `slots` | list[Slot] | One entry per expected stone (below) |
| `zones` | list[Zone] | Zone definitions (below) |
| `held_out` | bool | `true` for designs reserved for the unseen-design test split |
| `notes` | str | Free text |

### Slot

| Field | Type | Meaning |
|---|---|---|
| `slot_id` | str | Unique within the design, e.g. `C01` (centre), `H07` (halo accent) |
| `role` | `centre` \| `side` \| `accent` | Drives the severity role weight |
| `shape` | `round` \| `oval` \| `marquise` \| `pear` \| `princess` \| `cabochon` | Stone cut |
| `x`, `y` | float | Stone centre in design px |
| `diameter` | float > 0 | Diameter (major-axis length for elongated stones) in design px |
| `aspect` | 0 < float ≤ 1 | Minor/major axis ratio (1 for round) |
| `angle` | float | Orientation of the major axis in degrees |
| `colour`, `colour_name` | `#RRGGBB`, str | Specified stone colour |
| `prong_count` | int 0–8 | 0 means bezel setting |
| `tol_offset` | float > 0 | Allowed centre offset ÷ diameter (JewelSynth: centre 0.15, side 0.20, accent 0.25) |
| `tol_size` | float > 0 | Allowed \|observed diameter ÷ spec diameter − 1\| (JewelSynth: 0.15) |
| `zone_id` | str | Zone that contains the slot (`Z_CS` for centre stones, `Z_SET` otherwise) |

### Zone and `zones.png`

| zone_id | kind | Pixel value in `zones.png` | Default zone weight |
|---|---|---|---|
| `Z_CS` | `centre_setting` | 1 | 1.0 |
| `Z_SET` | `setting` | 2 | 0.8 |
| `Z_MF` | `metal_front` | 3 | 0.6 |
| `Z_ME` | `metal_edge` | 4 | 0.4 |

Pixel value 0 is background. Weights live in `configs/policy.yaml`, not in the spec.

## Validation rules (a spec that breaks any of them cannot be saved)
1. Slot ids are unique, and at least one slot and one zone exist.
2. Every slot lies fully inside the canonical frame.
3. Two stones may not overlap by more than 15% of the smaller stone's (minor) diameter.
4. Tolerances are > 0; roles and shapes are from the allowed lists; colours are `#RRGGBB`.
5. Every slot's `zone_id` exists in `zones`.
6. `symmetry_order` > 1 must map the layout onto itself: same role and size within 10% after rotation.

## Import formats

**JSON**: the `spec.json` structure above (`import_json`). If `zones` is missing, the four default
zones are added.

**CSV** (CAD export; `import_slots_csv`): one row per slot with this header:

```
slot_id,role,shape,x,y,diameter,aspect,angle,colour,colour_name,prong_count,tol_offset,tol_size,zone_id
C01,centre,round,512,512,112.6,1.0,0.0,#F2F4F8,white,4,0.15,0.15,Z_CS
H01,accent,round,512,428.4,26.6,1.0,0.0,#F2F4F8,white,2,0.25,0.15,Z_SET
```

Spec-level fields (id, name, symmetry order, metal, scale) are given as function or GUI arguments.
Missing `zone_id` defaults to `Z_CS` for centre stones and `Z_SET` otherwise. Imported specs get
`source = cad-import`.

**Golden image** (`source = golden-image`, Phase 9 GUI): stones are detected on a defect-free photo
and proposed as slots, with the largest stone suggested as centre and size groups as side/accent.
A human edits roles and tolerances before saving. Every suggestion is editable.
