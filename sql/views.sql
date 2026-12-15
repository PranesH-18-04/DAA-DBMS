-- AllocIQ Analytical & Graph SQL Views

-- Intermediate eligibility filter (CGPA, backlogs, branch) with matched skill counts.
CREATE VIEW v_edge_raw AS
SELECT p.student_id,
       p.opening_id,
       o.kind,
       p.rank AS pref_rank,
       s.cgpa,
       s.branch,
       (SELECT COUNT(*)
          FROM opening_skill os
          JOIN student_skill ss ON ss.skill_id = os.skill_id AND ss.student_id = s.student_id
         WHERE os.opening_id = o.opening_id) AS skills_matched,
       (SELECT COUNT(*)
          FROM opening_skill os
         WHERE os.opening_id = o.opening_id) AS skills_required
FROM preference p
JOIN student s ON s.student_id = p.student_id
JOIN opening o ON o.opening_id = p.opening_id
WHERE s.cgpa     >= o.min_cgpa
  AND s.backlogs <= o.max_backlogs
  AND EXISTS (
      SELECT 1
        FROM opening_branch ob
       WHERE ob.opening_id = o.opening_id
         AND ob.branch = s.branch
  );

-- Bipartite graph edges = eligible AND preferred (student, opening) pairs with >= 1 matched skill.
-- Explainable 0-1 match_score = 0.35*course_skill + 0.30*project + 0.25*domain + 0.10*(cgpa/10),
-- scaled to 0-100 integer `score` for flow-network edge costs.
CREATE VIEW v_candidate_edges AS
SELECT student_id,
       opening_id,
       kind,
       pref_rank,
       cgpa,
       skills_matched,
       skills_required,
       ROUND(course_skill_score, 4) AS course_skill_score,
       ROUND(project_score, 4) AS project_score,
       ROUND(domain_score, 4) AS domain_score,
       ROUND(cgpa_score, 4) AS cgpa_score,
       ROUND(
           0.35 * course_skill_score +
           0.30 * project_score +
           0.25 * domain_score +
           0.10 * cgpa_score,
           4
       ) AS match_score,
       CAST(ROUND(100.0 * (
           0.35 * course_skill_score +
           0.30 * project_score +
           0.25 * domain_score +
           0.10 * cgpa_score
       )) AS INTEGER) AS score
FROM (
    SELECT er.student_id,
           er.opening_id,
           er.kind,
           er.pref_rank,
           er.cgpa,
           er.skills_matched,
           er.skills_required,
           COALESCE(
               (SELECT SUM(
                           os.importance * COALESCE(
                               (SELECT AVG(sc.grade) / 100.0
                                  FROM student_course sc
                                  JOIN course_skill cs ON cs.course_id = sc.course_id
                                 WHERE sc.student_id = er.student_id
                                   AND cs.skill_id = os.skill_id),
                               0.0
                           )
                       ) / NULLIF(SUM(os.importance), 0)
                  FROM opening_skill os
                 WHERE os.opening_id = er.opening_id),
               0.0
           ) AS course_skill_score,
           COALESCE(
               (SELECT COUNT(DISTINCT CASE
                           WHEN EXISTS (
                               SELECT 1
                                 FROM project p
                                 JOIN project_skill ps ON ps.project_id = p.project_id
                                WHERE p.student_id = er.student_id
                                  AND ps.skill_id = os.skill_id
                           ) THEN os.skill_id
                       END) * 1.0 / NULLIF(COUNT(*), 0)
                  FROM opening_skill os
                 WHERE os.opening_id = er.opening_id),
               0.0
           ) AS project_score,
           CASE
               WHEN EXISTS (
                   SELECT 1
                     FROM opening_domain od
                     JOIN student_interest si ON si.domain_id = od.domain_id
                    WHERE od.opening_id = er.opening_id
                      AND si.student_id = er.student_id
               ) THEN 1.0
               ELSE COALESCE(
                   (SELECT MAX(rd.relation_weight)
                      FROM opening_domain od
                      JOIN student_interest si ON si.student_id = er.student_id
                      JOIN related_domain rd
                        ON (rd.domain_id = si.domain_id AND rd.related_domain_id = od.domain_id)
                        OR (rd.domain_id = od.domain_id AND rd.related_domain_id = si.domain_id)
                     WHERE od.opening_id = er.opening_id),
                   0.0
               )
           END AS domain_score,
           er.cgpa / 10.0 AS cgpa_score
    FROM v_edge_raw er
    WHERE er.skills_matched >= 1
) scored;

-- Latest algo_run per (algorithm, kind) so re-runs never duplicate rows in reporting views.
CREATE VIEW v_latest_algo_run AS
SELECT r.*
FROM algo_run r
WHERE r.run_id = (
    SELECT MAX(r2.run_id)
      FROM algo_run r2
     WHERE r2.algorithm = r.algorithm
       AND r2.kind = r.kind
);

-- Detailed allocations joined with latest runs and preference rank (LEFT JOIN preserves manual overrides).
CREATE VIEW v_allocation_detail AS
SELECT r.run_id,
       r.algorithm,
       r.kind,
       a.student_id,
       a.opening_id,
       p.rank AS pref_rank,
       a.is_manual_override,
       a.offer_status
FROM allocation a
JOIN v_latest_algo_run r ON r.run_id = a.run_id
LEFT JOIN preference p   ON p.student_id = a.student_id AND p.opening_id = a.opening_id;

-- Canonical optimal allocation (MinCostMaxFlow) with student & opening attributes.
CREATE VIEW v_final_allocation AS
SELECT s.student_id,
       s.roll_no,
       s.name,
       s.branch,
       s.cgpa,
       d.kind,
       o.opening_id,
       o.org_name,
       o.title,
       o.logo_url,
       o.brand_color,
       o.package_display,
       o.location,
       d.pref_rank,
       d.is_manual_override,
       d.offer_status
FROM v_allocation_detail d
JOIN student s ON s.student_id = d.student_id
JOIN opening o ON o.opening_id = d.opening_id
WHERE d.algorithm = 'MinCostMaxFlow';

-- Fill rate per opening under MinCostMaxFlow.
CREATE VIEW v_opening_fill_rate AS
SELECT o.opening_id,
       o.org_name,
       o.kind,
       o.title,
       o.logo_url,
       o.brand_color,
       o.package_display,
       o.location,
       o.capacity,
       COUNT(d.student_id) AS filled,
       ROUND(100.0 * COUNT(d.student_id) / o.capacity, 1) AS fill_pct
FROM opening o
LEFT JOIN v_allocation_detail d
       ON d.opening_id = o.opening_id
      AND d.algorithm = 'MinCostMaxFlow'
GROUP BY o.opening_id;

-- Students without a PLACEMENT seat under MinCostMaxFlow.
CREATE VIEW v_unplaced_students AS
SELECT s.student_id,
       s.roll_no,
       s.name,
       s.branch,
       s.cgpa,
       s.backlogs
FROM student s
WHERE NOT EXISTS (
    SELECT 1
      FROM v_allocation_detail d
     WHERE d.student_id = s.student_id
       AND d.algorithm = 'MinCostMaxFlow'
       AND d.kind = 'PLACEMENT'
);

-- Branch-wise placement breakdown under MinCostMaxFlow.
CREATE VIEW v_branch_placement AS
SELECT s.branch,
       COUNT(*) AS students,
       SUM(CASE WHEN d.student_id IS NOT NULL THEN 1 ELSE 0 END) AS placed,
       ROUND(100.0 * SUM(CASE WHEN d.student_id IS NOT NULL THEN 1 ELSE 0 END) / COUNT(*), 1) AS placed_pct
FROM student s
LEFT JOIN v_allocation_detail d
       ON d.student_id = s.student_id
      AND d.algorithm = 'MinCostMaxFlow'
      AND d.kind = 'PLACEMENT'
GROUP BY s.branch;

-- Side-by-side metrics across latest runs of all algorithms per category.
CREATE VIEW v_algo_comparison AS
SELECT run_id,
       algorithm,
       kind,
       matched,
       ROUND(avg_rank, 2) AS avg_rank,
       top_choice,
       blocking_pairs,
       ROUND(runtime_ms, 3) AS runtime_ms,
       augmentations
FROM v_latest_algo_run
ORDER BY kind, matched DESC, avg_rank;
