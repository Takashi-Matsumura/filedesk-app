/** 利用者に見せてよいエラー。これ以外の例外の内容は、画面に出さない */
export class Fail extends Error {
  constructor(
    readonly code: number,
    message: string,
    readonly more: Record<string, unknown> = {},
  ) {
    super(message);
  }
}
