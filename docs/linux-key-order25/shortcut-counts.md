# K avoided 7,629 result arrays in report aggregation

[Hosted run 52955107571](https://github.com/sanderlingbrowser/sanderling/actions/runs/52955107571) instrumented [K](https://github.com/sanderlingbrowser/sanderling/commit/c324edd7a4b4e193425f78b424246d0d495e6e42), built on [B](https://github.com/sanderlingbrowser/sanderling/commit/925ac2103327811f8f17d56c62ecfa4452b9a328). The [workflow](https://github.com/sanderlingbrowser/sanderling/blob/2e66ce5461eea4ca06b50873707142bd74046b5f/.github/workflows/speedometer-keys41.yml) used the locked Linux preview build with tail calls enabled. These counters measure JavaScript result arrays and their logical elements. They exclude private cache storage and cannot establish a speed gain or bytes saved.

| Workload | Successful calls | Fresh arrays | Ordinary hits | Short hits | Elements materialized | Elements avoided |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Report aggregation | 12,000 | 4,371 | 4,891 | 2,738 | 40,328 | 61,617 |
| Speedometer inside actions | 832,124 | 832,075 | 0 | 49 | 3,246,146 | 49 |
| Boundary or gap | 22,404 | 22,254 | 0 | 150 | 75,089 | 187 |
| Outside actions | 11,781 | 11,570 | 0 | 211 | 13,651 | 214 |
| Speedometer observed total | 866,309 | 865,899 | 0 | 410 | 3,334,886 | 450 |

The [report code](https://github.com/sanderlingbrowser/sanderling/blob/c324edd7a4b4e193425f78b424246d0d495e6e42/metrics/counts.js) checks seven fields and counts version names on each of 6,000 passes. The map grows from zero to ten names. That predicts `6,000 × 7 + 45 + 5,990 × 10 = 101,945` elements. K avoided **63.575% of arrays and 60.44% of elements**. Both threads closed, with zero exceptions. All 4,371 copies used the quick builtin. The 15 interpreter rejections covered ten cache misses, three budget checks and two handler mismatches. A retry may count twice and compiled calls can create arrays without visiting either guard.

[Speedometer 3.1](https://github.com/WebKit/Speedometer/tree/1386415be8fef2f6b6bbdbe1828872471c5d802a) covered 580 actions across ten iterations. All 49 confirmed hits came from synchronous `TodoMVC-Angular-Complex-DOM / Adding100Items`, **0.00589%** of successes assigned to actions. Across all timed actions the interpreter recorded 5,889 rejections. Of these, 4,657 preserved the result register, 1,162 had another consumer, 55 lacked a shape and 15 had a move. Only whole batches fitting one of 1,160 windows with a 1,003 µs margin qualified. One thread lacked a closing flush, leaving at most 31 further logical events and 127 rejections unobserved.

Reports returned `[6000,1000,2000,600]`. Pricing returned `[1771685,35433700]` with zero keys calls. K and Google Chrome 158.0.8127.88 both returned `keys length ok` on the [same fixture](https://github.com/sanderlingbrowser/sanderling/blob/2e66ce5461eea4ca06b50873707142bd74046b5f/tests/j8-keys-count41.js), including proxy throws, replacement, retained arrays and foreign realms. K recorded 159 ordinary hits, 5,623 short hits and seven builtin exceptions in that fixture.

## Offline replay

Save artifact `linux-keys41-K` as `hits41.zip`. Replay verified all 34 manifest entries and the eight harness inputs against the pinned source. An independent scan of the raw batches against every action interval reproduced the table.

```sh
echo "23d27afac1eb89b1e436dd2cdfee13c9146e50ee8f4e0cb160903ea99805f131  hits41.zip" | sha256sum -c -
unzip -q hits41.zip -d hits41
cd hits41
sha256sum -c trace.sha256
python3 -I trace_keys41.py review keys41
```
