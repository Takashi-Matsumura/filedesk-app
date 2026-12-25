const HOSTS = new Set((process.env.FILEDESK_HOSTS ?? "localhost:8120,127.0.0.1:8120,localhost:3000").split(","));

/** 知らない名前での接続を断る（DNS リバインディング対策） */
export const allowedHost = (host: string | null) => host !== null && HOSTS.has(host);
