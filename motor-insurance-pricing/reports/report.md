# Motor pricing study: results

## Split
| split | years | policies | exposure_years | claims |
|---|---|---|---|---|
| train | 2021, 2022, 2023 | 119861 | 114,145.700 | 7023 |
| validation | 2024 | 39953 | 37,991.800 | 2235 |
| test | 2025 | 39962 | 38,085.100 | 2183 |

## Cleaning log
| rule | rows_affected |
|---|---|
| drop duplicated policy rows (migration) | 1000 |
| drop impossible exposure (<= 0 or > 1 year) | 224 |
| vehicle value keyed in pence, divided by 100 | 397 |
| impute missing mileage (median by region and age band) | 9886 |
| drop duplicated claim rows | 36 |
| drop claims on unknown or removed policies | 14 |
| drop claims dated outside the policy year | 59 |
| exclude nil (withdrawn) claims from frequency and severity | 349 |
| cap large losses at £100,000 | 26 |

## Test year (2025)
| model | poisson_deviance | gini | actual_to_expected | mean_pure_premium |
|---|---|---|---|---|
| book average | 0.3367 | 0.0094 | 0.9426 | 290.7728 |
| current tariff | 0.3303 | 0.1614 | 1.0136 | 270.3974 |
| GLM | 0.3259 | 0.2082 | 1.0262 | 267.0713 |
| GBM | 0.3262 | 0.2141 | 1.0233 | 267.8340 |

## Validation year (2024)
| model | poisson_deviance | gini | actual_to_expected | mean_pure_premium |
|---|---|---|---|---|
| book average | 0.3416 | -0.0408 | 0.9707 | 290.7728 |
| current tariff | 0.3363 | 0.1737 | 1.0305 | 273.9090 |
| GLM | 0.3322 | 0.1974 | 1.0422 | 270.8212 |
| GBM | 0.3322 | 0.1743 | 1.0397 | 271.4819 |

## 95% cluster-bootstrap intervals (test)
- gini GBM: 0.2141 [0.1624, 0.2623]
- gini GLM: 0.2082 [0.1569, 0.2672]
- gini current tariff: 0.1614 [0.1139, 0.2191]
- gini gain GBM - GLM: 0.0059 [-0.0112, 0.0215]
- gini gain GLM - current tariff: 0.0468 [0.0248, 0.0702]
- deviance reduction GBM vs GLM: -0.0004 [-0.0011, 0.0004]

## Mispricing under the current tariff
| age_band | policies | exposure | actual | expected | actual_to_expected |
|---|---|---|---|---|---|
| 17-20 | 220 | 209.540 | 82,249.440 | 185,679.753 | 0.443 |
| 21-24 | 1458 | 1,381.608 | 533,585.489 | 723,652.474 | 0.737 |
| 25-29 | 3687 | 3,527.361 | 903,103.215 | 1,187,905.174 | 0.760 |
| 30-39 | 9757 | 9,297.143 | 2,136,910.381 | 2,261,202.185 | 0.945 |
| 40-49 | 8835 | 8,430.271 | 2,214,281.932 | 2,046,266.642 | 1.082 |
| 50-59 | 6445 | 6,123.019 | 1,423,478.704 | 1,488,483.775 | 0.956 |
| 60-69 | 4076 | 3,894.132 | 1,128,070.777 | 940,551.618 | 1.199 |
| 70+ | 5484 | 5,222.057 | 2,016,610.153 | 1,464,379.925 | 1.377 |

| region | policies | exposure | actual | expected | actual_to_expected |
|---|---|---|---|---|---|
| East Midlands | 2876 | 2,749.248 | 676,599.480 | 721,831.445 | 0.937 |
| East of England | 3651 | 3,469.310 | 825,261.577 | 892,550.755 | 0.925 |
| London | 5464 | 5,216.531 | 1,977,782.521 | 1,620,336.827 | 1.221 |
| North East | 1608 | 1,527.461 | 370,846.447 | 398,554.505 | 0.930 |
| North West | 4385 | 4,175.716 | 1,370,278.825 | 1,185,857.480 | 1.156 |
| Northern Ireland | 790 | 746.825 | 227,072.842 | 205,915.567 | 1.103 |
| Scotland | 3206 | 3,051.978 | 621,032.198 | 761,096.517 | 0.816 |
| South East | 5612 | 5,352.054 | 1,253,583.821 | 1,414,958.709 | 0.886 |
| South West | 3633 | 3,464.627 | 681,085.352 | 842,242.465 | 0.809 |
| Wales | 1919 | 1,824.593 | 514,533.521 | 461,165.566 | 1.116 |
| West Midlands | 3608 | 3,449.076 | 1,025,858.125 | 956,992.697 | 1.072 |
| Yorkshire and the Humber | 3210 | 3,057.712 | 894,355.380 | 836,619.015 | 1.069 |

| telematics | policies | exposure | actual | expected | actual_to_expected |
|---|---|---|---|---|---|
| 0 | 37510 | 35,743.372 | 9,897,233.709 | 9,497,374.221 | 1.042 |
| 1 | 2452 | 2,341.759 | 541,056.382 | 800,747.326 | 0.676 |

| vehicle_group_band | policies | exposure | actual | expected | actual_to_expected |
|---|---|---|---|---|---|
| 1-10 | 4663 | 4,463.561 | 985,146.957 | 1,052,847.806 | 0.936 |
| 11-20 | 13615 | 12,965.738 | 3,262,267.003 | 3,280,119.994 | 0.995 |
| 21-30 | 15064 | 14,352.784 | 3,887,240.923 | 3,972,838.868 | 0.978 |
| 31-40 | 5898 | 5,618.553 | 1,957,532.293 | 1,751,687.586 | 1.118 |
| 41-50 | 722 | 684.495 | 346,102.914 | 240,627.293 | 1.438 |

| young_high_group | policies | actual_cost | GLM | GBM | current tariff |
|---|---|---|---|---|---|
| 25 and over | 38,284.000 | 269.153 | 255.919 | 258.108 | 257.270 |
| under 25, group 30+ | 92.000 | 795.314 | 717.405 | 1,061.328 | 746.022 |
| under 25, group < 30 | 1,586.000 | 363.876 | 511.828 | 458.548 | 561.593 |

## Dislocation
| price_change | policies | share_pct |
|---|---|---|
| < -25% | 5434 | 13.6 |
| -25% to -10% | 11108 | 27.8 |
| -10% to -2% | 5909 | 14.8 |
| within 2% | 2548 | 6.4 |
| +2% to +10% | 4449 | 11.1 |
| +10% to +25% | 5305 | 13.3 |
| > +25% | 5209 | 13.0 |

## GLM frequency relativities
| factor | coefficient | relativity |
|---|---|---|
| age_band_17-20 | 0.886 | 2.425 |
| age_band_21-24 | 0.560 | 1.751 |
| age_band_70+ | 0.457 | 1.579 |
| vehicle_group_band_41-50 | 0.372 | 1.451 |
| region_London | 0.334 | 1.396 |
| age_band_25-29 | 0.218 | 1.244 |
| region_North West | 0.200 | 1.222 |
| vehicle_group_band_31-40 | 0.188 | 1.207 |
| log_mileage | 0.185 | 1.203 |
| age_band_30-39 | 0.093 | 1.098 |
| region_West Midlands | 0.088 | 1.092 |
| payment_monthly | 0.084 | 1.088 |
| region_Yorkshire and the Humber | 0.061 | 1.063 |
| age_band_60-69 | 0.052 | 1.053 |
| age_band_50-59 | 0.035 | 1.036 |
| region_North East | 0.032 | 1.033 |
| old_vehicle | 0.020 | 1.020 |
| log_vehicle_value | -0.003 | 0.997 |
| region_East Midlands | -0.010 | 0.990 |
| region_Northern Ireland | -0.033 | 0.967 |
| telematics | -0.040 | 0.961 |
| voluntary_excess | -0.047 | 0.954 |
| region_Scotland | -0.062 | 0.940 |
| region_Wales | -0.063 | 0.939 |
| region_East of England | -0.098 | 0.906 |
| region_South West | -0.112 | 0.894 |
| cover_tpft | -0.136 | 0.873 |
| vehicle_group_band_11-20 | -0.179 | 0.836 |
| ncd_years | -0.228 | 0.796 |
| vehicle_group_band_1-10 | -0.419 | 0.658 |
