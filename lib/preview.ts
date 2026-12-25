/** n は数値、b は太字、c は背景色、f は数式 */
export type Cell = { t: string; n?: true; b?: true; c?: string; f?: string };
/** more は、大きいため途中までしか入っていないこと */
export type Sheet = { name: string; rows: Cell[][]; more: boolean };
/** Excel のグラフ、図形、画像か、Word・PowerPoint・PDF の1ページ。src は PNG の data: URL。sheet は、ページのときと、シートが1つだけのときは空 */
export type Picture = { sheet: string; src: string };
/** more は、多いため途中までしか入っていないこと */
export type Pictures = { pictures: Picture[]; more: boolean };
/** pictures は、グラフや図があるか（別に受け取る） */
export type Preview = { kind: "table"; sheets: Sheet[]; pictures: boolean; moreSheets: boolean } | { kind: "text"; text: string; more: boolean };
