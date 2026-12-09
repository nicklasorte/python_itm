# ITU-R map files

Unmodified copies of the ITU-R digital products, checked against these
SHA-256 values every time they load (`python_itm.lookups.MAP_SHA256`).

| File | Source | Grid | SHA-256 |
| --- | --- | --- | --- |
| `TropoClim.txt` | ITU-R P.617-3 supplement, [R-REC-P.617-3-201309-S!!ZIP-E.zip](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.617-3-201309-S!!ZIP-E.zip) | 360 × 720, 0.5°, rows from 89.75° N, columns from 179.75° W; codes 0 (sea) to 7 | `05fee4e835f8f54cc6cf32d093fa414addacc99fc94812bf209de1ee44ff717c` |
| `N050.TXT` | ITU-R P.452-16 supplement, [R-REC-P.452-16-201507-S!!ZIP-E.zip](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.452-16-201507-S!!ZIP-E.zip) | 121 × 241, 1.5°, rows from 90° N, columns from 0° E | `d27590ce5c7cf7ff7b4457ce31b9bf3591f0b97e367732195de0f1a98bd35f2a` |

`N050.TXT` is byte-identical in the P.452-16 and P.452-18 supplements.
These are the files the WInnForum CBRS reference model and matlab_itm use.
ITU-R Recommendations and their data are free to download from the ITU;
they're included here so the package works offline, as Nick decided on
2026-12-08. The ITU publication pages say "All rights reserved"; Nick
reviewed that and decided on 2026-12-09 to keep the files in the package.
