/** n は数値、b は太字、c は背景色、f は数式、m は元のファイルから変わったこと、o はその元の内容 */
export type Cell = { t: string; n?: true; b?: true; c?: string; f?: string; m?: true; o?: string };
/** more は、大きいため途中までしか入っていないこと。added は足されたシート、changed は変わったセル、removed は減った行の数 */
export type Sheet = { name: string; rows: Cell[][]; more: boolean; added: boolean; changed: number; removed: number };
/** Excel のグラフ、図形、画像か、Word・PowerPoint・PDF の1ページ。src は PNG の data: URL。sheet は、ページのときと、シートが1つだけのときは空 */
export type Picture = { sheet: string; src: string };
/** more は、多いため途中までしか入っていないこと */
export type Pictures = { pictures: Picture[]; more: boolean };
/** pictures は、グラフや図があるか（別に受け取る）。base は比べた元のファイル（なければ空）、gone はなくなったシート */
export type Preview = { kind: "table"; sheets: Sheet[]; pictures: boolean; moreSheets: boolean; base: string; gone: string[] } | { kind: "text"; text: string; more: boolean };
