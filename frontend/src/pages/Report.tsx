import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Download } from "lucide-react";
import { Btn, ErrorBox, PageHeader, Spinner } from "../ui";
import { api } from "../api";

export default function Report() {
  const { id } = useParams(); const [url, setUrl] = useState(""); const [err, setErr] = useState("");
  // The report needs the bearer token, so it is fetched as a blob and previewed from an object URL.
  useEffect(() => { let u = ""; api.reportBlobUrl(id!).then((x) => { u = x; setUrl(x); }).catch((e) => setErr(e.message)); return () => { if (u) URL.revokeObjectURL(u); }; }, [id]);
  return (
    <>
      <PageHeader title="Case report" sub={<>Case <Link className="text-brand hover:underline" to={`/cases/${id}`}>{id}</Link>. Generated from the latest recorded investigation. Simulations are listed separately and excluded from findings.</>}
        actions={<Btn onClick={() => api.downloadReport(id!).catch((e) => setErr(e.message))}><Download className="h-4 w-4" />Download PDF</Btn>} />
      {err && <div className="mb-3"><ErrorBox error={err} /></div>}
      {url ? <div className="card overflow-hidden"><iframe title="Case report PDF" src={url} className="h-[78vh] w-full" /></div> : !err && <Spinner label="Generating report…" />}
      <p className="mt-3 text-xs text-slate-500">If the preview is blank your browser may block embedded PDFs. Use Download PDF.</p>
    </>
  );
}
