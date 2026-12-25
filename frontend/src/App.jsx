import { useEffect, useMemo, useState } from "react";
import "./App.css";

const API_URL = "http://127.0.0.1:8000";

function App() {
  const [activePage, setActivePage] = useState("dashboard");

  // -----------------------------
  // DATA
  // -----------------------------
  const [tenders, setTenders] = useState([]);
  const [selectedTenderId, setSelectedTenderId] = useState(null);

  const [tenderFile, setTenderFile] = useState(null);
  const [bidderFiles, setBidderFiles] = useState([]);

  const [selectedTender, setSelectedTender] = useState(null);
  const [tenderResults, setTenderResults] = useState(null);

  const [searchTerm, setSearchTerm] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("ALL");

  const [loading, setLoading] = useState(false);
  const [loadingTenders, setLoadingTenders] = useState(false);

  // -----------------------------
  // LOAD TENDERS
  // -----------------------------
  useEffect(() => {
    loadTenders();
  }, []);

  const loadTenders = async () => {
    setLoadingTenders(true);

    try {
      const response = await fetch(`${API_URL}/tenders`);

      if (!response.ok) {
        throw new Error("Unable to load tenders");
      }

      const data = await response.json();

      const tenderList = Array.isArray(data)
        ? data
        : data.tenders || [];

      setTenders(tenderList);

      if (tenderList.length > 0 && !selectedTenderId) {
        setSelectedTenderId(
          tenderList[0].id ||
          tenderList[0].tender_id
        );
      }
    } catch (error) {
      console.error(error);

      // Frontend can still operate before database
      // has any tenders.
      setTenders([]);
    } finally {
      setLoadingTenders(false);
    }
  };

  // -----------------------------
  // SELECT TENDER
  // -----------------------------
  const selectTender = async (tender) => {
    const id = tender.id || tender.tender_id;

    setSelectedTenderId(id);
    setSelectedTender(tender);
    setTenderResults(null);
    setBidderFiles([]);

    try {
      const response = await fetch(
        `${API_URL}/tenders/${id}`
      );

      if (response.ok) {
        const data = await response.json();

        setSelectedTender(
          data.tender || data
        );

        setTenderResults(
          data.results || data
        );
      }
    } catch (error) {
      console.error(error);
    }

    setActivePage("bidders");
  };

  // -----------------------------
  // ADD TENDER
  // -----------------------------
  const addTender = async () => {
    if (!tenderFile) {
      alert("Please select a tender document.");
      return;
    }

    const formData = new FormData();

    formData.append(
      "file",
      tenderFile
    );

    setLoading(true);

    try {
      const response = await fetch(
        `${API_URL}/tenders`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Failed to create tender"
        );
      }

      const newTender =
        data.tender || data;

      await loadTenders();

      setTenderFile(null);

      setSelectedTenderId(
        newTender.id ||
        newTender.tender_id
      );

      setSelectedTender(
        newTender
      );

      alert("Tender added successfully.");

      setActivePage("tenders");
    } catch (error) {
      console.error(error);
      alert(error.message);
    } finally {
      setLoading(false);
    }
  };

  // -----------------------------
  // ADD BIDDER FILES
  // -----------------------------
  const handleBidderFiles = (event) => {
    const selectedFiles =
      Array.from(event.target.files || []);

    if (!selectedFiles.length) {
      return;
    }

    setBidderFiles((previousFiles) => {
      const existingKeys = new Set(
        previousFiles.map(
          (file) =>
            `${file.name}-${file.size}-${file.lastModified}`
        )
      );

      const newFiles =
        selectedFiles.filter(
          (file) =>
            !existingKeys.has(
              `${file.name}-${file.size}-${file.lastModified}`
            )
        );

      return [
        ...previousFiles,
        ...newFiles,
      ];
    });

    event.target.value = "";
  };

  // -----------------------------
  // REMOVE BIDDER
  // -----------------------------
  const removeBidder = (index) => {
    setBidderFiles(
      (previousFiles) =>
        previousFiles.filter(
          (_, i) => i !== index
        )
    );
  };

  // -----------------------------
  // VERIFY BIDDERS FOR SELECTED
  // TENDER
  // -----------------------------
  const verifyBidders = async () => {
    if (!selectedTenderId) {
      alert("Please select a tender first.");
      return;
    }

    if (!bidderFiles.length) {
      alert(
        "Please add at least one bidder document."
      );
      return;
    }

    const formData = new FormData();

    formData.append(
      "tender_id",
      selectedTenderId
    );

    bidderFiles.forEach((file) => {
      formData.append(
        "bidder_files",
        file
      );
    });

    setLoading(true);

    try {
      const response = await fetch(
        `${API_URL}/tenders/${selectedTenderId}/verify-bidders`,
        {
          method: "POST",
          body: formData,
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail ||
          "Verification failed"
        );
      }

      setTenderResults(data);

      setActivePage("compliance");
    } catch (error) {
      console.error(error);
      alert(error.message);
    } finally {
      setLoading(false);
    }
  };

  // -----------------------------
  // STATUS
  // -----------------------------
  const getStatusClass = (status) => {
    switch (status) {
      case "COMPLIANT":
        return "compliant";

      case "NON_COMPLIANT":
        return "non-compliant";

      case "REVIEW":
      case "REVIEW_REQUIRED":
        return "review";

      default:
        return "pending";
    }
  };

  // -----------------------------
  // GET BIDDER RESULTS
  // -----------------------------
  const bidderResults =
    tenderResults?.bidder_results ||
    tenderResults?.results ||
    selectedTender?.bidder_results ||
    [];

  // -----------------------------
  // REQUIREMENTS
  // -----------------------------
  const totalRequirements =
    tenderResults?.tender?.requirements_found ||
    selectedTender?.requirements_found ||
    selectedTender?.requirement_count ||
    0;

  // -----------------------------
  // BIDDERS
  // -----------------------------
  const totalBidders =
    bidderResults.length ||
    tenderResults?.bidder_count ||
    selectedTender?.bidder_count ||
    0;

  // -----------------------------
  // QUALIFIED
  // -----------------------------
  const qualifiedBidders =
    bidderResults.filter(
      (bidder) =>
        bidder.qualification
          ?.qualification_status ===
        "QUALIFIED"
    ).length;

  // -----------------------------
  // NON QUALIFIED
  // -----------------------------
  const nonQualifiedBidders =
    bidderResults.filter(
      (bidder) =>
        bidder.qualification
          ?.qualification_status ===
        "NON_QUALIFIED"
    ).length;

  // -----------------------------
  // COMPLIANCE %
  // -----------------------------
  const compliancePercentage = useMemo(() => {
    if (!bidderResults.length) {
      return 0;
    }

    let total = 0;
    let compliant = 0;

    bidderResults.forEach((bidder) => {
      const qualification =
        bidder.qualification;

      if (!qualification) return;

      total +=
        qualification.total_requirements ||
        0;

      compliant +=
        qualification.compliant ||
        0;
    });

    if (!total) return 0;

    return Math.round(
      (compliant / total) * 100
    );
  }, [bidderResults]);

  // -----------------------------
  // CATEGORIES
  // -----------------------------
  const categories = [
    "ALL",
    ...new Set(
      tenders.map(
        (tender) =>
          tender.category ||
          tender.classification ||
          "General"
      )
    ),
  ];

  // -----------------------------
  // FILTER TENDERS
  // -----------------------------
  const filteredTenders =
    tenders.filter((tender) => {
      const title =
        tender.title ||
        tender.name ||
        tender.filename ||
        "";

      const category =
        tender.category ||
        tender.classification ||
        "General";

      const matchesSearch =
        title
          .toLowerCase()
          .includes(
            searchTerm.toLowerCase()
          );

      const matchesCategory =
        categoryFilter === "ALL" ||
        category === categoryFilter;

      return (
        matchesSearch &&
        matchesCategory
      );
    });

  // -----------------------------
  // NAVIGATION
  // -----------------------------
  const navigation = [
    {
      id: "dashboard",
      icon: "📊",
      label: "Dashboard",
    },
    {
      id: "tenders",
      icon: "📄",
      label: "Tenders",
    },
    {
      id: "bidders",
      icon: "🏢",
      label: "Bidders",
    },
    {
      id: "compliance",
      icon: "✓",
      label: "Compliance",
    },
    {
      id: "reports",
      icon: "📋",
      label: "Reports",
    },
  ];

  // ==================================================
  // DASHBOARD
  // ==================================================

  const DashboardPage = () => (
    <>
      <div className="page-header">
        <div>
          <h1>Procurement Dashboard</h1>

          <p>
            Multi-tender AI bidder compliance platform
          </p>
        </div>

        <div className="system-status">
          <span className="status-dot"></span>
          Backend Online
        </div>
      </div>

      <div className="dashboard-summary">

        <div className="summary-card">
          <span>Available Tenders</span>
          <strong>
            {tenders.length}
          </strong>
          <small>
            Active procurement opportunities
          </small>
        </div>

        <div className="summary-card">
          <span>Selected Tender</span>
          <strong>
            {selectedTender ? "1" : "0"}
          </strong>
          <small>
            Currently selected
          </small>
        </div>

        <div className="summary-card">
          <span>Total Bidders</span>
          <strong>
            {totalBidders}
          </strong>
          <small>
            For selected tender
          </small>
        </div>

        <div className="summary-card">
          <span>Compliance</span>
          <strong>
            {compliancePercentage}%
          </strong>
          <small>
            Selected tender
          </small>
        </div>

      </div>

      <section className="content-card">

        <div className="card-title-row">

          <div>
            <h2>
              Tender Search
            </h2>

            <p>
              Find a tender and manage its bidders
            </p>
          </div>

          <button
            className="primary-button"
            onClick={() =>
              setActivePage("tenders")
            }
          >
            + Add Tender
          </button>

        </div>

        <div className="search-row">

          <input
            className="search-input"
            placeholder="🔍 Search tender..."
            value={searchTerm}
            onChange={(event) =>
              setSearchTerm(
                event.target.value
              )
            }
          />

          <select
            className="filter-select"
            value={categoryFilter}
            onChange={(event) =>
              setCategoryFilter(
                event.target.value
              )
            }
          >
            {categories.map(
              (category) => (
                <option
                  key={category}
                  value={category}
                >
                  {category}
                </option>
              )
            )}
          </select>

        </div>

        <div className="tender-grid">

          {filteredTenders.map(
            (tender) => {

              const id =
                tender.id ||
                tender.tender_id;

              const title =
                tender.title ||
                tender.name ||
                tender.filename ||
                "Untitled Tender";

              const category =
                tender.category ||
                tender.classification ||
                "General";

              return (
                <div
                  className={`tender-card ${
                    selectedTenderId === id
                      ? "selected"
                      : ""
                  }`}
                  key={id}
                  onClick={() =>
                    selectTender(tender)
                  }
                >

                  <div className="tender-card-top">

                    <span className="tender-icon">
                      📄
                    </span>

                    <span className="tender-category">
                      {category}
                    </span>

                  </div>

                  <h3>
                    {title}
                  </h3>

                  <p>
                    {tender.description ||
                      "Tender opportunity available for bidder participation."}
                  </p>

                  <div className="tender-meta">

                    <span>
                      🏢{" "}
                      {tender.bidder_count ||
                        0} bidders
                    </span>

                    <span>
                      📋{" "}
                      {tender.requirements_found ||
                        tender.requirement_count ||
                        0} requirements
                    </span>

                  </div>

                  <button
                    className="select-tender-button"
                    onClick={(event) => {
                      event.stopPropagation();
                      selectTender(tender);
                    }}
                  >
                    Select Tender →
                  </button>

                </div>
              );
            }
          )}

          {!filteredTenders.length && (
            <div className="empty-small full-width">
              <span>📄</span>

              <h3>
                No tenders found
              </h3>

              <p>
                Add a tender or change your search.
              </p>
            </div>
          )}

        </div>

      </section>
    </>
  );

  // ==================================================
  // TENDERS
  // ==================================================

  const TendersPage = () => (
    <>
      <div className="page-header">

        <div>
          <h1>Tenders</h1>

          <p>
            Create and manage multiple procurement tenders
          </p>
        </div>

      </div>

      <section className="content-card">

        <div className="card-title-row">

          <div>
            <h2>
              Add New Tender
            </h2>

            <p>
              Each tender gets its own bidder pool and compliance records.
            </p>
          </div>

        </div>

        <label className="large-upload">

          <div className="upload-icon">
            📄
          </div>

          <h3>
            Tender Document
          </h3>

          <p>
            {tenderFile
              ? tenderFile.name
              : "Click to select PDF, DOCX or TXT"}
          </p>

          <input
            type="file"
            accept=".pdf,.docx,.txt"
            onChange={(event) =>
              setTenderFile(
                event.target.files?.[0] ||
                null
              )
            }
          />

        </label>

        {tenderFile && (
          <div className="selected-file">
            <span>📄</span>

            <div>
              <strong>
                {tenderFile.name}
              </strong>

              <small>
                Ready to create tender
              </small>
            </div>

            <button
              onClick={() =>
                setTenderFile(null)
              }
            >
              Remove
            </button>
          </div>
        )}

        <button
          className="verify-button"
          onClick={addTender}
          disabled={
            loading ||
            !tenderFile
          }
        >
          {loading
            ? "Creating Tender..."
            : "➕ Create New Tender"}
        </button>

      </section>

      <section className="content-card">

        <div className="card-title-row">

          <div>
            <h2>
              Tender Registry
            </h2>

            <p>
              {tenders.length} tender(s) available
            </p>
          </div>

        </div>

        <div className="tender-list">

          {tenders.map(
            (tender) => {

              const id =
                tender.id ||
                tender.tender_id;

              return (
                <div
                  className="tender-list-row"
                  key={id}
                >

                  <div className="tender-list-icon">
                    📄
                  </div>

                  <div className="tender-list-info">

                    <strong>
                      {tender.title ||
                        tender.name ||
                        tender.filename}
                    </strong>

                    <span>
                      {tender.category ||
                        tender.classification ||
                        "General"}
                    </span>

                  </div>

                  <div className="tender-list-stat">

                    <strong>
                      {tender.bidder_count ||
                        0}
                    </strong>

                    <span>
                      Bidders
                    </span>

                  </div>

                  <button
                    className="secondary-button"
                    onClick={() =>
                      selectTender(tender)
                    }
                  >
                    Open
                  </button>

                </div>
              );
            }
          )}

        </div>

      </section>
    </>
  );

  // ==================================================
  // BIDDERS
  // ==================================================

  const BiddersPage = () => (
    <>
      <div className="page-header">

        <div>
          <h1>Bidders</h1>

          <p>
            Bidders are isolated by tender
          </p>
        </div>

      </div>

      {!selectedTender ? (
        <div className="empty-state">

          <div className="empty-icon">
            📄
          </div>

          <h2>
            Select a Tender
          </h2>

          <p>
            Choose a tender before adding or viewing bidders.
          </p>

          <button
            className="primary-button"
            onClick={() =>
              setActivePage("tenders")
            }
          >
            Browse Tenders
          </button>

        </div>
      ) : (
        <>
          <section className="selected-tender-banner">

            <div>
              <span>
                CURRENT TENDER
              </span>

              <h2>
                {selectedTender.title ||
                  selectedTender.name ||
                  selectedTender.filename}
              </h2>

              <p>
                {selectedTender.category ||
                  selectedTender.classification ||
                  "General"}
              </p>
            </div>

            <button
              className="secondary-button"
              onClick={() =>
                setActivePage("tenders")
              }
            >
              Change Tender
            </button>

          </section>

          <section className="content-card">

            <div className="card-title-row">

              <div>
                <h2>
                  Add Bidders
                </h2>

                <p>
                  These bidders will belong only to this tender.
                </p>
              </div>

            </div>

            <label className="large-upload">

              <div className="upload-icon">
                🏢
              </div>

              <h3>
                Bidder Documents
              </h3>

              <p>
                Select multiple bidder documents
              </p>

              <input
                type="file"
                accept=".pdf,.docx,.txt"
                multiple
                onChange={
                  handleBidderFiles
                }
              />

            </label>

            {bidderFiles.length > 0 && (
              <div className="selected-bidders">

                <div className="selected-header">

                  <div>
                    <h2>
                      New Bidders
                    </h2>

                    <p>
                      {bidderFiles.length} bidder documents selected
                    </p>
                  </div>

                  <span className="bidder-count">
                    {bidderFiles.length}
                  </span>

                </div>

                <div className="bidder-grid">

                  {bidderFiles.map(
                    (file, index) => (
                      <div
                        className="selected-bidder"
                        key={`${file.name}-${file.size}-${file.lastModified}`}
                      >

                        <div className="bidder-number">
                          {index + 1}
                        </div>

                        <div className="bidder-info">

                          <strong>
                            Bidder {index + 1}
                          </strong>

                          <span>
                            {file.name}
                          </span>

                        </div>

                        <button
                          className="remove-button"
                          onClick={() =>
                            removeBidder(
                              index
                            )
                          }
                        >
                          Remove
                        </button>

                      </div>
                    )
                  )}

                </div>

              </div>
            )}

            <button
              className="verify-button"
              onClick={
                verifyBidders
              }
              disabled={
                loading ||
                !bidderFiles.length
              }
            >
              {loading
                ? "⏳ Verifying Bidders..."
                : "🚀 Verify Bidders for This Tender"}
            </button>

          </section>
        </>
      )}
    </>
  );

  // ==================================================
  // COMPLIANCE
  // ==================================================

  const CompliancePage = () => (
    <>
      <div className="page-header">

        <div>
          <h1>
            Compliance
          </h1>

          <p>
            Tender-specific bidder compliance analysis
          </p>
        </div>

      </div>

      {!selectedTender ? (
        <div className="empty-state">

          <div className="empty-icon">
            ✓
          </div>

          <h2>
            No Tender Selected
          </h2>

          <p>
            Select a tender to view its compliance.
          </p>

        </div>
      ) : (
        <>
          <section className="selected-tender-banner">

            <div>
              <span>
                COMPLIANCE FOR
              </span>

              <h2>
                {selectedTender.title ||
                  selectedTender.name ||
                  selectedTender.filename}
              </h2>
            </div>

            <div className="compliance-circle">
              <strong>
                {compliancePercentage}%
              </strong>

              <span>
                Compliance
              </span>
            </div>

          </section>

          <section className="stats-grid">

            <div className="stat-card">
              <span>
                Requirements
              </span>

              <strong>
                {totalRequirements}
              </strong>
            </div>

            <div className="stat-card">
              <span>
                Bidders
              </span>

              <strong>
                {totalBidders}
              </strong>
            </div>

            <div className="stat-card success">
              <span>
                Qualified
              </span>

              <strong>
                {qualifiedBidders}
              </strong>
            </div>

            <div className="stat-card danger">
              <span>
                Non-Qualified
              </span>

              <strong>
                {nonQualifiedBidders}
              </strong>
            </div>

          </section>

          <section className="content-card">

            <div className="card-title-row">

              <div>
                <h2>
                  Overall Compliance
                </h2>

                <p>
                  Aggregate compliance across bidders for this tender
                </p>
              </div>

              <strong className="large-percentage">
                {compliancePercentage}%
              </strong>

            </div>

            <div className="progress-container">

              <div
                className="progress-bar"
                style={{
                  width: `${compliancePercentage}%`,
                }}
              ></div>

            </div>

            <div className="legend">

              <span>
                <i className="legend-dot compliant"></i>
                Compliant
              </span>

              <span>
                <i className="legend-dot non-compliant"></i>
                Non-Compliant
              </span>

              <span>
                <i className="legend-dot review"></i>
                Review
              </span>

              <span>
                <i className="legend-dot pending"></i>
                Pending
              </span>

            </div>

          </section>

          <section className="content-card">

            <div className="card-title-row">

              <div>
                <h2>
                  Bidder Compliance Comparison
                </h2>

                <p>
                  Each bidder is evaluated independently against this tender.
                </p>
              </div>

            </div>

            <div className="comparison-list">

              {bidderResults.map(
                (bidder, index) => {

                  const qualification =
                    bidder.qualification ||
                    {};

                  const total =
                    qualification.total_requirements ||
                    0;

                  const compliant =
                    qualification.compliant ||
                    0;

                  const percentage =
                    total
                      ? Math.round(
                          (compliant /
                            total) *
                            100
                        )
                      : 0;

                  return (
                    <div
                      className="comparison-row"
                      key={
                        bidder.bidder
                          ?.document_id ||
                        index
                      }
                    >

                      <div className="comparison-name">

                        <div className="small-avatar">
                          {index + 1}
                        </div>

                        <div>
                          <strong>
                            Bidder {index + 1}
                          </strong>

                          <span>
                            {
                              bidder.bidder
                                ?.filename
                            }
                          </span>
                        </div>

                      </div>

                      <div className="comparison-progress">

                        <div className="comparison-track">

                          <div
                            className="comparison-fill"
                            style={{
                              width: `${percentage}%`,
                            }}
                          ></div>

                        </div>

                        <strong>
                          {percentage}%
                        </strong>

                      </div>

                      <div
                        className={`badge ${
                          qualification
                            .qualification_status ===
                          "QUALIFIED"
                            ? "qualified"
                            : "not-qualified"
                        }`}
                      >
                        {
                          qualification
                            .qualification_status ||
                          "PENDING"
                        }
                      </div>

                    </div>
                  );
                }
              )}

            </div>

          </section>

          <section className="results-card">

            <div className="results-header">

              <div>
                <h2>
                  Detailed Verification
                </h2>

                <p>
                  Requirement-level verification for every bidder
                </p>
              </div>

            </div>

            {bidderResults.map(
              (bidder, bidderIndex) => (
                <div
                  className="bidder-result-card"
                  key={
                    bidder.bidder
                      ?.document_id ||
                    bidderIndex
                  }
                >

                  <div className="bidder-header">

                    <div className="bidder-title">

                      <div className="big-avatar">
                        {bidderIndex + 1}
                      </div>

                      <div>
                        <h3>
                          Bidder {bidderIndex + 1}
                        </h3>

                        <span>
                          {
                            bidder.bidder
                              ?.filename
                          }
                        </span>

                        <small>
                          ID:{" "}
                          {
                            bidder.bidder
                              ?.document_id
                          }
                        </small>
                      </div>

                    </div>

                    <div
                      className={`qualification ${
                        bidder.qualification
                          ?.qualification_status ===
                        "QUALIFIED"
                          ? "qualified"
                          : "not-qualified"
                      }`}
                    >
                      {
                        bidder.qualification
                          ?.qualification_status ||
                        "PENDING"
                      }
                    </div>

                  </div>

                  <div className="bidder-stats">

                    <div>
                      <strong>
                        {bidder.qualification
                          ?.compliant || 0}
                      </strong>
                      <span>
                        Compliant
                      </span>
                    </div>

                    <div>
                      <strong>
                        {bidder.qualification
                          ?.non_compliant || 0}
                      </strong>
                      <span>
                        Non-Compliant
                      </span>
                    </div>

                    <div>
                      <strong>
                        {bidder.qualification
                          ?.review || 0}
                      </strong>
                      <span>
                        Review
                      </span>
                    </div>

                    <div>
                      <strong>
                        {bidder.qualification
                          ?.pending || 0}
                      </strong>
                      <span>
                        Pending
                      </span>
                    </div>

                  </div>

                  <div className="requirements">

                    {bidder.verification
                      ?.verification_results
                      ?.map(
                        (
                          item,
                          requirementIndex
                        ) => (
                          <div
                            className="requirement-row"
                            key={
                              item.requirement_id ||
                              requirementIndex
                            }
                          >

                            <span className="req-id">
                              {
                                item.requirement_id
                              }
                            </span>

                            <span
                              className={`status ${getStatusClass(
                                item.status
                              )}`}
                            >
                              {item.status ===
                              "COMPLIANT"
                                ? "✓ COMPLIANT"
                                : item.status}
                            </span>

                            <div className="evidence">

                              <strong>
                                {item.remarks ||
                                  "No remarks"}
                              </strong>

                              {item.evidence_found && (
                                <p>
                                  {
                                    item.evidence_found
                                  }
                                </p>
                              )}

                            </div>

                          </div>
                        )
                      )}

                  </div>

                </div>
              )
            )}

            {!bidderResults.length && (
              <div className="empty-small">
                <span>✓</span>

                <h3>
                  No verification results
                </h3>

                <p>
                  Add bidders and run verification for this tender.
                </p>
              </div>
            )}

          </section>
        </>
      )}
    </>
  );

  // ==================================================
  // REPORTS
  // ==================================================

  const ReportsPage = () => (
    <>
      <div className="page-header">

        <div>
          <h1>
            Reports
          </h1>

          <p>
            Tender-wise procurement analytics
          </p>
        </div>

      </div>

      <div className="reports-grid">

        <div className="report-card">

          <div className="report-icon">
            📄
          </div>

          <h2>
            Tender Report
          </h2>

          <p>
            Total procurement opportunities in the system.
          </p>

          <div className="report-number">
            {tenders.length}
          </div>

          <span>
            Total Tenders
          </span>

        </div>

        <div className="report-card">

          <div className="report-icon">
            🏢
          </div>

          <h2>
            Bidder Report
          </h2>

          <p>
            Bidders participating in selected tender.
          </p>

          <div className="report-number">
            {totalBidders}
          </div>

          <span>
            Selected Tender Bidders
          </span>

        </div>

        <div className="report-card">

          <div className="report-icon">
            ✓
          </div>

          <h2>
            Compliance Report
          </h2>

          <p>
            Average compliance for selected tender.
          </p>

          <div className="report-number">
            {compliancePercentage}%
          </div>

          <span>
            Compliance
          </span>

        </div>

        <div className="report-card">

          <div className="report-icon">
            🏆
          </div>

          <h2>
            Qualified Bidders
          </h2>

          <p>
            Bidders that passed qualification.
          </p>

          <div className="report-number">
            {qualifiedBidders}
          </div>

          <span>
            Qualified
          </span>

        </div>

      </div>

      {selectedTender && (
        <section className="content-card">

          <div className="card-title-row">

            <div>
              <h2>
                Current Tender Report
              </h2>

              <p>
                {
                  selectedTender.title ||
                  selectedTender.name ||
                  selectedTender.filename
                }
              </p>
            </div>

          </div>

          <div className="report-chart">

            {bidderResults.map(
              (bidder, index) => {

                const qualification =
                  bidder.qualification ||
                  {};

                const total =
                  qualification.total_requirements ||
                  0;

                const compliant =
                  qualification.compliant ||
                  0;

                const percentage =
                  total
                    ? Math.round(
                        (compliant /
                          total) *
                          100
                      )
                    : 0;

                return (
                  <div
                    className="chart-column"
                    key={index}
                  >

                    <div className="chart-value">
                      {percentage}%
                    </div>

                    <div className="chart-bar-container">

                      <div
                        className="chart-bar"
                        style={{
                          height: `${percentage}%`,
                        }}
                      ></div>

                    </div>

                    <span>
                      B{index + 1}
                    </span>

                  </div>
                );
              }
            )}

          </div>

        </section>
      )}
    </>
  );

  // ==================================================
  // SETTINGS
  // ==================================================

  const SettingsPage = () => (
    <>
      <div className="page-header">

        <div>
          <h1>
            Settings
          </h1>

          <p>
            Application configuration
          </p>
        </div>

      </div>

      <div className="content-card">

        <div className="setting-row">

          <div>
            <strong>
              Backend API
            </strong>

            <span>
              {API_URL}
            </span>
          </div>

          <span className="settings-online">
            ● Online
          </span>

        </div>

        <div className="setting-row">

          <div>
            <strong>
              Multi-Tender Support
            </strong>

            <span>
              Each tender maintains an independent bidder pool.
            </span>
          </div>

          <span className="settings-enabled">
            Enabled
          </span>

        </div>

        <div className="setting-row">

          <div>
            <strong>
              AI Verification
            </strong>

            <span>
              Requirement extraction and bidder compliance analysis
            </span>
          </div>

          <span className="settings-enabled">
            Enabled
          </span>

        </div>

      </div>
    </>
  );

  // ==================================================
  // PAGE SWITCH
  // ==================================================

  const renderPage = () => {
    switch (activePage) {

      case "tenders":
        return <TendersPage />;

      case "bidders":
        return <BiddersPage />;

      case "compliance":
        return <CompliancePage />;

      case "reports":
        return <ReportsPage />;

      case "settings":
        return <SettingsPage />;

      default:
        return <DashboardPage />;
    }
  };

  // ==================================================
  // APP
  // ==================================================

  return (
    <div className="dashboard">

      <aside className="sidebar">

        <div className="logo">

          <div className="logo-icon">
            ✓
          </div>

          <div>
            <h2>
              BidVerify
            </h2>

            <span>
              AI Procurement
            </span>
          </div>

        </div>

        <nav className="main-nav">

          {navigation.map(
            (item) => (
              <button
                key={item.id}
                className={`nav-item ${
                  activePage === item.id
                    ? "active"
                    : ""
                }`}
                onClick={() =>
                  setActivePage(
                    item.id
                  )
                }
              >
                <span>
                  {item.icon}
                </span>

                {item.label}
              </button>
            )
          )}

        </nav>

        <div className="sidebar-bottom">

          <button
            className={`nav-item ${
              activePage ===
              "settings"
                ? "active"
                : ""
            }`}
            onClick={() =>
              setActivePage(
                "settings"
              )
            }
          >
            <span>
              ⚙
            </span>

            Settings
          </button>

        </div>

      </aside>

      <main className="main">
        {renderPage()}
      </main>

    </div>
  );
}

export default App;