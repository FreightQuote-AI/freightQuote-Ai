# Maritime map

The route desk uses the active route dataset for IDs, distance, transit time, transfer count and pricing. Map estimates do not change those values. The same endpoint pair can therefore share an estimated corridor across different commercial routes.

## Geographic sources

`backend/app/datasets/port_locations_wpi.csv` contains a curated subset of named NGA World Port Index, 25th edition reference points. Each row records its WPI index and country. The public [WPI feature service](https://services9.arcgis.com/j1CY4yzWfwptbTWN/arcgis/rest/services/WorldPortIndex_WFL1/FeatureServer/0) provides the original `INDEX_NO`, `PORT_NAME`, `COUNTRY`, `LATITUDE` and `LONGITUDE` fields. These are port reference points, not berth positions. Mumbai and Jawaharlal Nehru Port have separate records. Add new ports only after confirming the named record and country.

Singapore uses the explicitly identified WPI #50000 Keppel (East Singapore) reference point within the port. The source label names Keppel so the reference is not mistaken for a berth or a vessel position.

The pinned [searoute-py](https://github.com/genthalili/searoute-py) package generates indicative lines from its sea network, based on the Eurostat network and earlier Oak Ridge shipping lanes. Its maintainers explicitly prohibit navigational use. Lines are dashed and labelled **ESTIMATED MARITIME ROUTE**. The network may snap to offshore points, so the line need not touch the port marker. It does not identify transfers or represent vessel tracking. If the network cannot produce a usable track, the map labels the connection schematic and warns that it may cross land. Unsupported ports remain unplotted.

Sourced route stops and verified sailing geometry remain separate from estimates. New quotation snapshots retain the generated estimate and source when present. Existing snapshots and database route records are unchanged. No schema migration is needed for this feature.

Quotation responses resolve missing historical coordinates on a detached display copy and label the result as resolved for display. They never write the fallback into the stored snapshot. If a sea-network estimate is unavailable, quotation maps show supported endpoints without a connecting line.

The read-only [corridor coverage report](maritime_coverage.csv) lists each active origin–destination pair and the availability of a WPI-based estimate. Regenerate it from `backend` with

```powershell
.\.venv\Scripts\python.exe scripts/report_maritime_coverage.py --output ../docs/maritime_coverage.csv
```

The report describes reference-based estimates only. Sourced, verified route tracks are handled separately when present. The live database checked for this implementation contained no active route-stop rows.

## Start locally

From the repository root, start the backend in PowerShell

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In another PowerShell window, from the repository root

```powershell
Set-Location frontend
npm install
npm run dev
```
