"use client";

import { Building2, Briefcase, Cpu, Database, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";

type SkillRow = {
  id: number;
  name: string;
  category: string;
  suggested_project_template: string;
};

type CompanyRow = {
  id: number;
  name: string;
  industry: string;
  website: string | null;
  is_sample: boolean;
};

type RoleRow = {
  id: number;
  company_id: number;
  company_name: string;
  title: string;
  domain: string;
  min_cgpa: number;
  max_backlogs: number;
  allowed_branches: string[];
  ctc_min_lpa: number;
  ctc_max_lpa: number;
  open_seats: number;
  required_skills: Array<{ skill_id: number; skill_name: string; min_level: number; weight: number }>;
  related_roles: Array<{
    target_role_id: number;
    target_title: string;
    target_company: string;
    relation_weight: number;
    reason: string;
  }>;
};

type PlacementRow = {
  id: number;
  company_name: string;
  role_title: string;
  academic_year: number;
  branch: string;
  package_lpa: number;
  selected: boolean;
  consent_given: boolean;
  is_sample: boolean;
};

export default function FacultyManagePage() {
  const [tab, setTab] = useState<"skills" | "companies" | "roles" | "placements">("skills");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [skills, setSkills] = useState<SkillRow[]>([]);
  const [companies, setCompanies] = useState<CompanyRow[]>([]);
  const [roles, setRoles] = useState<RoleRow[]>([]);
  const [placements, setPlacements] = useState<PlacementRow[]>([]);

  // Forms
  const [skillName, setSkillName] = useState("");
  const [skillCategory, setSkillCategory] = useState("Systems");
  const [skillProject, setSkillProject] = useState("");

  const [compName, setCompName] = useState("");
  const [compIndustry, setCompIndustry] = useState("Software");
  const [compWebsite, setCompWebsite] = useState("");

  const [roleCompId, setRoleCompId] = useState<number>(1);
  const [roleTitle, setRoleTitle] = useState("");
  const [roleDomain, setRoleDomain] = useState("Backend");
  const [roleCgpa, setRoleCgpa] = useState("7.0");
  const [roleBacklogs, setRoleBacklogs] = useState("0");
  const [roleBranches, setRoleBranches] = useState("CSE,IT");
  const [roleCtcMin, setRoleCtcMin] = useState("14");
  const [roleCtcMax, setRoleCtcMax] = useState("18");
  const [roleSeats, setRoleSeats] = useState("4");
  const [roleSkillId, setRoleSkillId] = useState<number>(1);
  const [roleSkillLevel, setRoleSkillLevel] = useState("3");
  const [roleSkillWeight, setRoleSkillWeight] = useState("0.8");

  const [recCompanyId, setRecCompanyId] = useState<number>(1);
  const [recRoleId, setRecRoleId] = useState<number>(1);
  const [recYear, setRecYear] = useState("2026");
  const [recBranch, setRecBranch] = useState("CSE");
  const [recPackage, setRecPackage] = useState("16.0");
  const [recSelected, setRecSelected] = useState(true);
  const [recCgpa, setRecCgpa] = useState("8.2");

  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const [sk, co, ro, pl] = await Promise.all([
        apiFetch<{ skills: SkillRow[] }>("/api/faculty/skills"),
        apiFetch<{ companies: CompanyRow[] }>("/api/faculty/companies"),
        apiFetch<{ roles: RoleRow[] }>("/api/faculty/roles"),
        apiFetch<{ records: PlacementRow[] }>("/api/faculty/placements?limit=100"),
      ]);
      setSkills(sk.skills);
      setCompanies(co.companies);
      setRoles(ro.roles);
      setPlacements(pl.records);
      if (co.companies.length > 0) {
        setRoleCompId(co.companies[0].id);
        setRecCompanyId(co.companies[0].id);
      }
      if (sk.skills.length > 0) setRoleSkillId(sk.skills[0].id);
      if (ro.roles.length > 0) setRecRoleId(ro.roles[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load catalog");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleAddSkill(e: React.FormEvent) {
    e.preventDefault();
    setNotice(null);
    setError(null);
    try {
      await apiFetch("/api/faculty/skills", {
        method: "POST",
        body: JSON.stringify({
          name: skillName,
          category: skillCategory,
          suggested_project_template: skillProject,
        }),
      });
      setSkillName("");
      setSkillProject("");
      setNotice("Skill created and logged in audit_logs.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Skill creation failed");
    }
  }

  async function handleDeleteSkill(id: number) {
    setNotice(null);
    setError(null);
    try {
      await apiFetch(`/api/faculty/skills/${id}`, { method: "DELETE" });
      setNotice(`Skill #${id} deleted.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot delete skill in use");
    }
  }

  async function handleAddCompany(e: React.FormEvent) {
    e.preventDefault();
    setNotice(null);
    setError(null);
    try {
      await apiFetch("/api/faculty/companies", {
        method: "POST",
        body: JSON.stringify({
          name: compName,
          industry: compIndustry,
          website: compWebsite || null,
        }),
      });
      setCompName("");
      setCompWebsite("");
      setNotice("Company created and logged in audit_logs.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Company creation failed");
    }
  }

  async function handleAddRole(e: React.FormEvent) {
    e.preventDefault();
    setNotice(null);
    setError(null);
    try {
      await apiFetch("/api/faculty/roles", {
        method: "POST",
        body: JSON.stringify({
          company_id: Number(roleCompId),
          title: roleTitle,
          domain: roleDomain,
          min_cgpa: Number(roleCgpa),
          max_backlogs: Number(roleBacklogs),
          allowed_branches: roleBranches.split(",").map((s) => s.trim()).filter(Boolean),
          ctc_min_lpa: Number(roleCtcMin),
          ctc_max_lpa: Number(roleCtcMax),
          open_seats: Number(roleSeats),
          required_skills: [
            {
              skill_id: Number(roleSkillId),
              min_level: Number(roleSkillLevel),
              weight: Number(roleSkillWeight),
            },
          ],
        }),
      });
      setRoleTitle("");
      setNotice("Role created with eligibility & required skill rules.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Role creation failed");
    }
  }

  async function handleAddPlacement(e: React.FormEvent) {
    e.preventDefault();
    setNotice(null);
    setError(null);
    try {
      await apiFetch("/api/faculty/placements", {
        method: "POST",
        body: JSON.stringify({
          company_id: Number(recCompanyId),
          role_id: Number(recRoleId),
          academic_year: Number(recYear),
          branch: recBranch,
          package_lpa: Number(recPackage),
          selected: recSelected,
          cgpa: Number(recCgpa),
          backlogs: 0,
          skill_fit_score: 0.72,
          skill_coverage: 0.75,
          consent_given: false,
        }),
      });
      setNotice("Placement record added and logged.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create placement record");
    }
  }

  async function handleDeletePlacement(id: number) {
    setNotice(null);
    setError(null);
    try {
      await apiFetch(`/api/faculty/placements/${id}`, { method: "DELETE" });
      setNotice(`Placement record #${id} deleted.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete record");
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar active="faculty-manage" />

      <main className="max-w-[1280px] w-full mx-auto px-4 sm:px-6 py-8 flex flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-bold tracking-tight">Catalog &amp; Records Management</h1>
            <p className="text-[14px] text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Manage skills, companies, roles, required skill weights, eligibility cutoffs, and placement records. Every mutation is audit-logged.
            </p>
          </div>
          <Link href="/faculty" className="text-[13px] font-semibold underline">
            Back to Dashboard
          </Link>
        </div>

        <div className="flex flex-wrap gap-2 border-b border-light-outline-variant dark:border-dark-outline-variant pb-3">
          {[
            { id: "skills", label: `Skills (${skills.length})`, icon: Cpu },
            { id: "companies", label: `Companies (${companies.length})`, icon: Building2 },
            { id: "roles", label: `Roles & Rules (${roles.length})`, icon: Briefcase },
            { id: "placements", label: `Placements (${placements.length})`, icon: Database },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id as typeof tab)}
              className={`inline-flex items-center gap-1.5 px-4 py-2 rounded text-[13px] font-semibold transition-colors ${
                tab === id
                  ? "bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary"
                  : "border border-light-outline-variant dark:border-dark-outline-variant hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container"
              }`}
            >
              <Icon className="w-4 h-4" aria-hidden="true" />
              {label}
            </button>
          ))}
        </div>

        {error && (
          <div className="rounded-lg bg-light-error-container text-light-on-error-container p-4 text-[14px]">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-lg bg-light-primary/10 dark:bg-dark-primary/15 text-light-primary dark:text-dark-primary p-4 text-[14px] font-medium">
            {notice}
          </div>
        )}

        {loading ? (
          <div className="p-6 rounded-lg border border-light-outline-variant">Loading catalog...</div>
        ) : (
          <>
            {tab === "skills" && (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <form
                  onSubmit={handleAddSkill}
                  className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-3 h-fit"
                >
                  <h2 className="text-[16px] font-semibold">Add Skill</h2>
                  <input
                    required
                    value={skillName}
                    onChange={(e) => setSkillName(e.target.value)}
                    placeholder="Skill name (e.g. Kubernetes)"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <input
                    required
                    value={skillCategory}
                    onChange={(e) => setSkillCategory(e.target.value)}
                    placeholder="Category"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <textarea
                    required
                    rows={3}
                    value={skillProject}
                    onChange={(e) => setSkillProject(e.target.value)}
                    placeholder="Suggested starter project template..."
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <button
                    type="submit"
                    className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold"
                  >
                    <Plus className="w-4 h-4" aria-hidden="true" />
                    Create Skill
                  </button>
                </form>

                <div className="lg:col-span-2 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 overflow-x-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-light-outline-variant dark:border-dark-outline-variant">
                      <tr>
                        <th className="py-2 pr-3">Name</th>
                        <th className="py-2 pr-3">Category</th>
                        <th className="py-2 pr-3">Starter Project Template</th>
                        <th className="py-2 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                      {skills.map((sk) => (
                        <tr key={sk.id}>
                          <td className="py-2 pr-3 font-semibold">{sk.name}</td>
                          <td className="py-2 pr-3">{sk.category}</td>
                          <td className="py-2 pr-3 text-light-on-surface-variant dark:text-dark-on-surface-variant">
                            {sk.suggested_project_template}
                          </td>
                          <td className="py-2 text-right">
                            <button
                              type="button"
                              onClick={() => handleDeleteSkill(sk.id)}
                              aria-label={`Delete ${sk.name}`}
                              className="p-1.5 rounded text-light-error hover:bg-light-error-container"
                            >
                              <Trash2 className="w-4 h-4" aria-hidden="true" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {tab === "companies" && (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <form
                  onSubmit={handleAddCompany}
                  className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-3 h-fit"
                >
                  <h2 className="text-[16px] font-semibold">Add Company</h2>
                  <input
                    required
                    value={compName}
                    onChange={(e) => setCompName(e.target.value)}
                    placeholder="Company name"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <input
                    required
                    value={compIndustry}
                    onChange={(e) => setCompIndustry(e.target.value)}
                    placeholder="Industry"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <input
                    value={compWebsite}
                    onChange={(e) => setCompWebsite(e.target.value)}
                    placeholder="Website (optional)"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <button
                    type="submit"
                    className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold"
                  >
                    <Plus className="w-4 h-4" aria-hidden="true" />
                    Add Company
                  </button>
                </form>

                <div className="lg:col-span-2 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 overflow-x-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-light-outline-variant dark:border-dark-outline-variant">
                      <tr>
                        <th className="py-2 pr-3">Company</th>
                        <th className="py-2 pr-3">Industry</th>
                        <th className="py-2">Dataset</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                      {companies.map((c) => (
                        <tr key={c.id}>
                          <td className="py-2 pr-3 font-semibold">{c.name}</td>
                          <td className="py-2 pr-3">{c.industry}</td>
                          <td className="py-2">{c.is_sample ? "SAMPLE" : "LIVE"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {tab === "roles" && (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <form
                  onSubmit={handleAddRole}
                  className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-3 h-fit"
                >
                  <h2 className="text-[16px] font-semibold">Add Role &amp; Eligibility</h2>
                  <select
                    value={roleCompId}
                    onChange={(e) => setRoleCompId(Number(e.target.value))}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  >
                    {companies.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                  <input
                    required
                    value={roleTitle}
                    onChange={(e) => setRoleTitle(e.target.value)}
                    placeholder="Role title"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <input
                    required
                    value={roleDomain}
                    onChange={(e) => setRoleDomain(e.target.value)}
                    placeholder="Domain"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="number"
                      step="0.1"
                      value={roleCgpa}
                      onChange={(e) => setRoleCgpa(e.target.value)}
                      placeholder="Min CGPA"
                      className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <input
                      type="number"
                      value={roleBacklogs}
                      onChange={(e) => setRoleBacklogs(e.target.value)}
                      placeholder="Max backlogs"
                      className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                  </div>
                  <input
                    value={roleBranches}
                    onChange={(e) => setRoleBranches(e.target.value)}
                    placeholder="Branches (comma-separated)"
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  />
                  <div className="grid grid-cols-3 gap-2">
                    <input
                      type="number"
                      step="0.5"
                      value={roleCtcMin}
                      onChange={(e) => setRoleCtcMin(e.target.value)}
                      placeholder="Min CTC"
                      className="rounded px-2 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <input
                      type="number"
                      step="0.5"
                      value={roleCtcMax}
                      onChange={(e) => setRoleCtcMax(e.target.value)}
                      placeholder="Max CTC"
                      className="rounded px-2 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <input
                      type="number"
                      value={roleSeats}
                      onChange={(e) => setRoleSeats(e.target.value)}
                      placeholder="Seats"
                      className="rounded px-2 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                  </div>
                  <label className="text-[12px] font-semibold">Primary Required Skill (min level &amp; weight)</label>
                  <div className="grid grid-cols-3 gap-2">
                    <select
                      value={roleSkillId}
                      onChange={(e) => setRoleSkillId(Number(e.target.value))}
                      className="col-span-1 rounded px-2 py-2 text-[12px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    >
                      {skills.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                    <input
                      type="number"
                      min={1}
                      max={5}
                      value={roleSkillLevel}
                      onChange={(e) => setRoleSkillLevel(e.target.value)}
                      className="rounded px-2 py-2 text-[12px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <input
                      type="number"
                      min={0.1}
                      max={1.0}
                      step={0.1}
                      value={roleSkillWeight}
                      onChange={(e) => setRoleSkillWeight(e.target.value)}
                      className="rounded px-2 py-2 text-[12px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                  </div>
                  <button
                    type="submit"
                    className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold"
                  >
                    <Plus className="w-4 h-4" aria-hidden="true" />
                    Create Role
                  </button>
                </form>

                <div className="lg:col-span-2 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 overflow-x-auto">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-light-outline-variant dark:border-dark-outline-variant">
                      <tr>
                        <th className="py-2 pr-3">Company / Role</th>
                        <th className="py-2 pr-3">Eligibility</th>
                        <th className="py-2 pr-3">Required Skills</th>
                        <th className="py-2">Related Roles</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                      {roles.map((r) => (
                        <tr key={r.id}>
                          <td className="py-2 pr-3">
                            <div className="font-semibold">{r.company_name}</div>
                            <div>{r.title}</div>
                            <div className="text-[11px] text-light-on-surface-variant">
                              {r.ctc_min_lpa}-{r.ctc_max_lpa} LPA · {r.open_seats} seats
                            </div>
                          </td>
                          <td className="py-2 pr-3 text-[12px]">
                            CGPA &ge; {r.min_cgpa}, Backlogs &le; {r.max_backlogs}
                            <div className="text-light-on-surface-variant">{r.allowed_branches.join(", ")}</div>
                          </td>
                          <td className="py-2 pr-3 text-[12px]">
                            {r.required_skills.map((s) => `${s.skill_name} (L${s.min_level}, w=${s.weight})`).join(", ")}
                          </td>
                          <td className="py-2 text-[12px]">
                            {r.related_roles.length === 0
                              ? "—"
                              : r.related_roles.map((rel) => `${rel.target_title} (${rel.relation_weight})`).join(", ")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {tab === "placements" && (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <form
                  onSubmit={handleAddPlacement}
                  className="rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-3 h-fit"
                >
                  <h2 className="text-[16px] font-semibold">Add Placement Record</h2>
                  <select
                    value={recCompanyId}
                    onChange={(e) => setRecCompanyId(Number(e.target.value))}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  >
                    {companies.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                  <select
                    value={recRoleId}
                    onChange={(e) => setRecRoleId(Number(e.target.value))}
                    className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                  >
                    {roles
                      .filter((r) => r.company_id === recCompanyId)
                      .map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.title}
                        </option>
                      ))}
                  </select>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="number"
                      value={recYear}
                      onChange={(e) => setRecYear(e.target.value)}
                      placeholder="Year"
                      className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <input
                      value={recBranch}
                      onChange={(e) => setRecBranch(e.target.value)}
                      placeholder="Branch"
                      className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="number"
                      step="0.5"
                      value={recPackage}
                      onChange={(e) => setRecPackage(e.target.value)}
                      placeholder="CTC (LPA)"
                      className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                    <input
                      type="number"
                      step="0.1"
                      value={recCgpa}
                      onChange={(e) => setRecCgpa(e.target.value)}
                      placeholder="Snapshot CGPA"
                      className="rounded px-3 py-2 text-[13px] bg-light-surface-container-low dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant"
                    />
                  </div>
                  <label className="inline-flex items-center gap-2 text-[13px]">
                    <input
                      type="checkbox"
                      checked={recSelected}
                      onChange={(e) => setRecSelected(e.target.checked)}
                    />
                    Candidate selected
                  </label>
                  <button
                    type="submit"
                    className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary text-[13px] font-semibold"
                  >
                    <Plus className="w-4 h-4" aria-hidden="true" />
                    Add Record
                  </button>
                </form>

                <div className="lg:col-span-2 rounded-lg bg-light-surface-container-lowest dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant p-5 overflow-x-auto max-h-[540px]">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-light-outline-variant dark:border-dark-outline-variant">
                      <tr>
                        <th className="py-2 pr-3">ID</th>
                        <th className="py-2 pr-3">Company / Role</th>
                        <th className="py-2 pr-3">Year · Branch</th>
                        <th className="py-2 pr-3">CTC</th>
                        <th className="py-2 pr-3">Outcome</th>
                        <th className="py-2 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
                      {placements.map((p) => (
                        <tr key={p.id}>
                          <td className="py-2 pr-3 tabular-nums">#{p.id}</td>
                          <td className="py-2 pr-3">
                            <span className="font-semibold">{p.company_name}</span> — {p.role_title}
                          </td>
                          <td className="py-2 pr-3">
                            {p.academic_year} · {p.branch}
                          </td>
                          <td className="py-2 pr-3 tabular-nums">{p.package_lpa} LPA</td>
                          <td className="py-2 pr-3">
                            {p.selected ? "Selected" : "Unselected"}
                          </td>
                          <td className="py-2 text-right">
                            <button
                              type="button"
                              onClick={() => handleDeletePlacement(p.id)}
                              aria-label={`Delete placement ${p.id}`}
                              className="p-1.5 rounded text-light-error hover:bg-light-error-container"
                            >
                              <Trash2 className="w-4 h-4" aria-hidden="true" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
