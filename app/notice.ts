"use client";

import { useEffect, useRef, useState } from "react";

const TITLE = "ファイルデスク（試作）";
const KEY = "notice";
const usable = () => typeof window !== "undefined" && "Notification" in window && window.isSecureContext;

/** 作業が終わったことを、ほかの画面を見ている人に知らせる。タブの題名はいつも変え、ブラウザの通知は希望した人にだけ出す。
 *  通知は画面の外にも残るので、ファイル名や依頼の内容は入れない。busy の undefined は、まだ始めていないこと */
export function useNotice(busy: boolean | undefined, failed: boolean) {
  const [on, setOn] = useState(() => usable() && Notification.permission === "granted" && localStorage.getItem(KEY) === "1");
  const was = useRef(busy);

  useEffect(() => {
    const ended = was.current === true && busy === false;
    was.current = busy;
    if (busy) document.title = `作業中… ${TITLE}`;
    else if (ended && document.hidden) {
      const text = failed ? "作業が止まりました" : "作業が終わりました";
      document.title = `【${text}】${TITLE}`;
      if (on)
        try {
          const n = new Notification("ファイルデスク", { body: `${text}。結果を確かめてください。`, tag: "filedesk" });
          n.onclick = () => {
            window.focus();
            n.close();
          };
        } catch {} // 通知を出せない環境では、題名だけで知らせる
    } else if (!document.hidden) document.title = TITLE;
  }, [busy, failed, on]);

  // 画面に戻ってきたら、題名を元に戻す
  useEffect(() => {
    const back = () => {
      if (!document.hidden && was.current !== true) document.title = TITLE;
    };
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, []);

  async function toggle() {
    if (!on && (await Notification.requestPermission()) !== "granted")
      throw new Error(
        "ブラウザがこのページの通知を止めています。シークレットウィンドウでは通知を使えないので、通常のウィンドウで開いてください。通常のウィンドウで出たときは、アドレスの左の印から通知を許可してください",
      );
    localStorage.setItem(KEY, on ? "0" : "1");
    setOn(!on);
  }
  return { can: usable(), on, toggle };
}
