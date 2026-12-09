# Reference data

These files are copied unchanged from
[nicklasorte/matlab_itm](https://github.com/nicklasorte/matlab_itm) at
commit `a59880a`, folder `tests/reference/`. Don't edit them or add files
here. `SHA256SUMS` lists every copied file, and
`tests/test_reference_hashes.py` checks them.

The expected values come from the NTIA/ITS C++ ITM v1.4 (NTIA/itm
`183ad95`, identical in `src/` and `include/` to the pinned `62168e6`). How
they were made, and the generators, are in matlab_itm
`tests/reference/generator/`.

| File | Contents |
| --- | --- |
| `rand_cases.csv`, `rand_pfls.csv`, `rand_expected.csv` | 740 random point-to-point cases on 155 profiles |
| `edge_cases.csv`, `edge_pfls.csv`, `edge_expected.csv` | 74 edge cases |
| `branch_cases.csv`, `branch_pfls.csv`, `branch_expected.csv` | 41 cases that reach every reachable C++ branch |
| `area_cases.csv`, `area_expected.csv` | 2,143 area-mode cases |
| `itu_lookup_expected.csv` | Radio climate and N₀ at 309 points (WInnForum reference code) |
| `ntia_p2p.csv`, `ntia_pfls.csv`, `ntia_example_pfl.txt` | NTIA's published point-to-point examples |

Expected-file columns: `case, rtn, warnings, A_db, A_ref, A_fs, d_km,
delta_h, dh0, dh1, he0, he1, th0, th1, N_s, mode`. The point-to-point files
come from `ITM_P2P_TLS_Ex` and the area file from `ITM_AREA_TLS_Ex`. When
`rtn` is 1000 or more, the C++ returned an error and the other values are 0.
