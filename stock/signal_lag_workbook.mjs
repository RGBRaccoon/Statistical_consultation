import fs from "node:fs/promises";
import { pathToFileURL } from "node:url";
import path from "node:path";
import os from "node:os";

const lib = path.join(os.homedir(), ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs");
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(lib));
const book = Workbook.create();
const sheets = JSON.parse(await fs.readFile(process.argv[2] ?? ".tmp/signal_lag.json", "utf8"));
for (const [name, rows] of Object.entries(sheets)) {
  const sheet = book.worksheets.add(name);
  const header = rows[0];
  const last = String.fromCharCode(64 + header.length);
  sheet.getRange("A1:"+last+rows.length).values = rows;
  const headings = sheet.getRange("A1:"+last+"1");
  headings.format.fill = "#185650";
  headings.format.font.color = "#FFFFFF";
  headings.format.font.bold = true;
  sheet.freezePanes.freezeRows(1);
  for (const [i, field] of header.entries()) {
    const col = String.fromCharCode(65+i);
    const range = sheet.getRange(col+"1:"+col+rows.length);
    range.format.columnWidth = field==="조건" ? 60 : field==="내용" ? 108 : 16;
    if (field.includes("평균일")) range.setNumberFormat("0.00");
    if (field.endsWith("률")) range.setNumberFormat("0.00%");
  }
}
const out = await SpreadsheetFile.exportXlsx(book);
await out.save(process.argv[3] ?? "stock/results/signal_lag.xlsx");
