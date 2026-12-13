# AMS telemetry samples

Only selected numeric, material, color and slot fields from public ha-bambulab issue reports are retained. Device identifiers, network data and unrelated diagnostic content were excluded. Nonzero RFID identifiers were replaced by synthetic digits. These samples test parsing, not RFID uniqueness.

- [X1C, three units](https://github.com/greghesp/ha-bambulab/issues/2122)
- [P1S](https://github.com/greghesp/ha-bambulab/issues/2171)
- [A1](https://github.com/greghesp/ha-bambulab/issues/1377)
- [H2D with AMS HT and AMS 2 Pro](https://github.com/greghesp/ha-bambulab/issues/2254)

The external holder, partial reports and malformed data are covered separately in test_reports.py.
