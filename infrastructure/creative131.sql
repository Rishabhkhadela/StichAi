-- Candidate migration only. Existing projects, members and versions are authoritative.
-- Use a private service role and bind the authenticated profile on every traversal.
CREATE TABLE creative_briefs (
  project_id UUID PRIMARY KEY REFERENCES projects(id),
  brief JSON NOT NULL
);
CREATE TABLE creative_requests (
  project_id UUID NOT NULL REFERENCES creative_briefs(project_id),
  id UUID NOT NULL,
  request_json JSON NOT NULL,
  state VARCHAR NOT NULL,
  created TIMESTAMP NOT NULL,
  PRIMARY KEY(project_id,id)
);
CREATE TABLE creative_revisions (
  project_id UUID NOT NULL REFERENCES creative_briefs(project_id),
  id UUID NOT NULL,
  parent UUID,
  generation UUID,
  object_key VARCHAR UNIQUE NOT NULL,
  sha256 VARCHAR(64) NOT NULL CHECK(length(sha256)=64),
  provenance JSON NOT NULL,
  created TIMESTAMP NOT NULL,
  PRIMARY KEY(project_id,id),
  UNIQUE(project_id,id,sha256),
  FOREIGN KEY(project_id,parent) REFERENCES creative_revisions(project_id,id),
  FOREIGN KEY(project_id,generation) REFERENCES creative_requests(project_id,id)
);
CREATE TABLE creative_approvals (
  project_id UUID NOT NULL,
  id UUID NOT NULL,
  revision UUID NOT NULL,
  sha256 VARCHAR(64) NOT NULL,
  reviewer UUID NOT NULL REFERENCES profiles(id),
  created TIMESTAMP NOT NULL,
  PRIMARY KEY(project_id,id),
  FOREIGN KEY(project_id,revision,sha256) REFERENCES creative_revisions(project_id,id,sha256)
);
CREATE UNIQUE INDEX creative_version_scope ON versions(project_id,id);
CREATE TABLE creative_conversions (
  project_id UUID NOT NULL,
  approval UUID NOT NULL,
  version_id UUID NOT NULL,
  PRIMARY KEY(project_id,version_id),
  FOREIGN KEY(project_id,approval) REFERENCES creative_approvals(project_id,id),
  FOREIGN KEY(project_id,version_id) REFERENCES versions(project_id,id)
);
