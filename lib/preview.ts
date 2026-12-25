/** n は数値、b は太字、c は背景色、f は数式 */
export type Cell = { t: string; n?: true; b?: true; c?: string; f?: string };
/** more は、大きいため途中までしか入っていないこと */
export type Sheet = { name: string; rows: Cell[][]; more: boolean };
export type Preview = { kind: "table"; sheets: Sheet[]; charts: number; moreSheets: boolean } | { kind: "text"; text: string; more: boolean };
