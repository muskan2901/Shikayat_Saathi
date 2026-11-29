import { useConsole } from "../context";
import { LangToggle, scopeText } from "../Layout";
import { titleCase } from "../lib/format";
import { useI18n } from "../lib/i18n";
import { Card, MaskedPhone } from "../ui/primitives";
import { Avatar, button } from "../../ui/kit";
import { Languages, LogOut } from "lucide-react";

export function ProfilePage() {
  const { me, departments, logout } = useConsole();
  const { t, lang } = useI18n();
  const rows: [string, React.ReactNode][] = [
    [t("profile.role"), titleCase(me.role)],
    [t("profile.scope"), scopeText(me, departments, lang)],
    ...(me.office ? [["Office", me.office.name] as [string, React.ReactNode]] : []),
    [t("profile.phone"), me.phone_last4 ? <MaskedPhone last4={me.phone_last4} /> : <span className="text-ink-soft">{t("call.noPhone")}</span>],
  ];
  return (
    <div className="mx-auto max-w-xl space-y-5">
      <h1 className="text-2xl font-bold tracking-tight">{t("profile.title")}</h1>
      <Card padded={false}>
        <div className="flex items-center gap-4 border-b border-line p-5">
          <Avatar name={me.name} size="lg" />
          <div className="min-w-0">
            <p className="truncate text-lg font-bold">{me.name}</p>
            {me.designation && <p className="truncate text-sm text-ink-soft">{me.designation}</p>}
          </div>
        </div>
        <dl className="divide-y divide-line">
          {rows.map(([k, v]) => (
            <div key={k} className="grid gap-1 px-5 py-3 sm:grid-cols-[12rem_1fr]">
              <dt className="text-sm text-ink-soft">{k}</dt>
              <dd className="text-sm font-medium">{v}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <Card title={t("lang.toggle")} icon={Languages}>
        <LangToggle />
      </Card>
      <button type="button" className={button({ variant: "dangerSoft", size: "lg", block: true })} onClick={logout}><LogOut aria-hidden="true" className="size-5" />{t("nav.logout")}</button>
    </div>
  );
}
