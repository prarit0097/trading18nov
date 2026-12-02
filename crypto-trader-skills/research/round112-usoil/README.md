# FXCM public USOil sample availability

The dated EURUSD control returned 120 valid hourly rows. Eight USOil week paths and a daily USOil path for the relevant 2023 periods each returned HTTP 404. A legacy documented EURUSD path also returned 404. This checks the linked public file service at known paths. Original FMZ USOIL provider and date-aligned execution are still unavailable.

Run python -B probe_usoil_samples.py with a scratch directory to repeat the public archive checks. The output records status, body digest and any gzip candle interval. [FXCM sample file documentation](https://github.com/fxcm/MarketData/blob/master/README.md)
