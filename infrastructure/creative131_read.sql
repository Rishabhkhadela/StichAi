-- Parameters come from verified authentication and the requested project.
SELECT r.id, r.object_key, r.sha256, g.id AS generation, g.state, c.version_id
FROM projects p
JOIN members m ON m.workspace_id=p.workspace_id
JOIN creative_revisions r ON r.project_id=p.id
LEFT JOIN creative_requests g ON g.project_id=p.id AND g.id=r.generation
LEFT JOIN creative_approvals a ON a.project_id=p.id AND a.revision=r.id AND a.sha256=r.sha256
LEFT JOIN creative_conversions c ON c.project_id=p.id AND c.approval=a.id
WHERE p.deleted IS NULL AND m.user_id=:profile AND p.id=:project AND r.id=:revision
