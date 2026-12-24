// 价目表（W64、D84）：AI 回答价钱照这里写的；ADMIN 改，STAFF 只能看。清空 = 问价钱一律转员工。
// 只送 price_info，不会动到 Slots & auto-confirm 的设定。

import { useEffect, useState, type FormEvent } from "react";
import * as api from "../../api";
import { CheckIcon } from "lucide-react";
import { ErrorBox, Field, Loading, SectionTitle } from "../../components";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";
import { Textarea } from "../../components/ui/textarea";
import { useAction, useLoad } from "../../hooks";

export default function PricesSection({ canEdit }: { canEdit: boolean }) {
  const settings = useLoad(() => api.settings.clinic(), []);
  const [text, setText] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const action = useAction();

  useEffect(() => {
    if (settings.data) setText(settings.data.price_info ?? "");
  }, [settings.data]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (text === null) return;
    let result: string | null = null;
    if (await action.run(async () => (result = (await api.settings.updateClinic({ price_info: text })).price_info))) {
      setText(result ?? "");
      setSaved(true);
    }
  }

  if (text === null) {
    return (
      <>
        <ErrorBox message={settings.error} onRetry={settings.reload} />
        {settings.loading && <Loading />}
      </>
    );
  }

  return (
    <Card className="max-w-4xl">
      <CardContent>
        <form className="flex flex-col gap-5" onSubmit={submit}>
          <SectionTitle title="Price list for the AI">
            The AI answers price questions only from this text, in the patient's language. Anything not written here
            goes to staff. Leave it empty to send every price question to staff.
          </SectionTitle>
          <Field
            label="Prices (RM)"
            help="Write it in English; one treatment per line. Ranges are fine: the AI says the doctor confirms the price."
          >
            <Textarea
              className="font-mono text-[13px] leading-normal font-normal"
              rows={24}
              maxLength={10000}
              value={text}
              readOnly={!canEdit}
              onChange={(e) => {
                setSaved(false);
                setText(e.target.value);
              }}
            />
          </Field>

          <ErrorBox message={action.error} />
          {canEdit && (
            <div className="flex items-center gap-3">
              <Button type="submit" disabled={action.busy}>Save</Button>
              {saved && (
                <span className="flex items-center gap-1 text-sm font-medium text-success">
                  <CheckIcon className="size-4" aria-hidden="true" />
                  Saved.
                </span>
              )}
            </div>
          )}
        </form>
      </CardContent>
    </Card>
  );
}
