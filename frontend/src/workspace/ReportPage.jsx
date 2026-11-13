import "./reportPage.css";

const REPORT_URL = "/sample-report.pdf";

function ReportPage() {
  return (
    <div className="report-page">
      <div className="report-pdf-wrap">
        <iframe className="report-pdf-frame" src={REPORT_URL} title="Full match report" />
      </div>
    </div>
  );
}

export default ReportPage;
