import { ResearchDesk } from "@/components/research-desk";
import {
  companies,
  defaultSelection,
  getDeskSelection,
} from "@/lib/fixture-provider";

type Query = Record<string, string | string[] | undefined>;
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<Query>;
}) {
  const query = await searchParams;
  const company = Array.isArray(query.company)
    ? ""
    : (query.company ?? defaultSelection.company);
  const date = Array.isArray(query.date)
    ? ""
    : (query.date ?? defaultSelection.date);
  const selection = getDeskSelection(company, date);
  return (
    <ResearchDesk
      key={company + "/" + date}
      companies={companies}
      company={company}
      date={date}
      report={selection.report}
      error={selection.error}
    />
  );
}
