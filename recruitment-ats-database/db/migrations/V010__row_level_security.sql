-- Row-level security.
--
--  * Recruiters and team leads see the agency's whole candidate database, but only the
--    requisitions (and so applications, interviews and offers) owned by their own team.
--  * Hiring managers see only their own requisitions, and only candidates the agency has
--    shortlisted for them: they never see the raw applicant pool or anyone's CV before that.
--  * Reporting sees aggregate views only, never a table with personal data.
--
-- The application connects as a login that is a member of one of these roles and sets
-- ats.user_id for each request (set_config('ats.user_id', '42', true)).

create function my_role() returns user_role
language sql
stable
security definer
set search_path = public
as $$
    select role from app_user where user_id = current_app_user() and active;
$$;

create function my_team() returns bigint
language sql
stable
security definer
set search_path = public
as $$
    select team_id from app_user where user_id = current_app_user() and active;
$$;

-- Requisitions the current user may see. Security definer so policies on other tables can
-- call it without recursing into requisition's own policy.
create function can_see_requisition(p_requisition_id bigint) returns boolean
language sql
stable
security definer
set search_path = public
as $$
    select exists (
        select 1
        from requisition as r
        inner join app_user as owner on r.owner_id = owner.user_id
        where
            r.requisition_id = p_requisition_id
            and (
                (my_role() in ('recruiter', 'team_lead') and owner.team_id = my_team())
                or (my_role() = 'hiring_manager' and r.hiring_manager_id = current_app_user())
                or my_role() = 'admin'
            )
    );
$$;

-- Whether an application has ever reached the shortlist (hiring managers' threshold).
create function was_shortlisted(p_application_id bigint) returns boolean
language sql
stable
security definer
set search_path = public
as $$
    select exists (
        select 1 from application_stage_history
        where application_id = p_application_id and stage in ('shortlisted', 'interview', 'offer', 'hired')
    );
$$;

create function can_see_application(p_application_id bigint) returns boolean
language sql
stable
security definer
set search_path = public
as $$
    select exists (
        select 1 from application as a
        where
            a.application_id = p_application_id
            and can_see_requisition(a.requisition_id)
            and (my_role() <> 'hiring_manager' or was_shortlisted(a.application_id))
    );
$$;

alter table requisition enable row level security;
alter table application enable row level security;
alter table application_stage_history enable row level security;
alter table candidate enable row level security;
alter table interview enable row level security;
alter table offer enable row level security;
alter table placement enable row level security;

create policy requisition_visible on requisition
for select to ats_recruiter, ats_hiring_manager
using (can_see_requisition(requisition_id));

create policy requisition_recruiter_write on requisition
for update to ats_recruiter
using (can_see_requisition(requisition_id))
with check (can_see_requisition(requisition_id));

create policy application_visible on application
for select to ats_recruiter, ats_hiring_manager
using (can_see_application(application_id));

create policy application_recruiter_insert on application
for insert to ats_recruiter
with check (can_see_requisition(requisition_id));

create policy application_update on application
for update to ats_recruiter, ats_hiring_manager
using (can_see_application(application_id))
with check (can_see_requisition(requisition_id));

create policy history_visible on application_stage_history
for select to ats_recruiter, ats_hiring_manager
using (can_see_application(application_id));

create policy history_write on application_stage_history
for all to ats_recruiter, ats_hiring_manager
using (can_see_application(application_id))
with check (can_see_application(application_id));

create policy candidate_recruiter on candidate
for all to ats_recruiter
using (true)
with check (true);

create policy candidate_hiring_manager on candidate
for select to ats_hiring_manager
using (
    exists (
        select 1 from application as a
        where a.candidate_id = candidate.candidate_id and can_see_application(a.application_id)
    )
);

create policy interview_visible on interview
for all to ats_recruiter, ats_hiring_manager
using (can_see_application(application_id))
with check (can_see_application(application_id));

create policy offer_visible on offer
for all to ats_recruiter, ats_hiring_manager
using (can_see_application(application_id))
with check (can_see_application(application_id));

create policy placement_visible on placement
for select to ats_recruiter, ats_hiring_manager
using (can_see_requisition(requisition_id));

create policy placement_recruiter_write on placement
for insert to ats_recruiter
with check (can_see_requisition(requisition_id));

grant usage on schema public to ats_recruiter, ats_hiring_manager, ats_reporting;
grant select on client, team, app_user, skill, skill_closure, stage_transition, bank_holiday
to ats_recruiter, ats_hiring_manager;
grant select, insert, update on candidate, candidate_skill, requisition, requisition_skill,
application, application_stage_history, interview, scorecard, offer, placement,
candidate_ownership, calendar_block, interview_note, candidate_merge_log
to ats_recruiter;
grant select on candidate, candidate_skill, requisition, requisition_skill, offer, placement
to ats_hiring_manager;
grant select, update on application to ats_hiring_manager;
grant select, insert, update on application_stage_history, interview, calendar_block
to ats_hiring_manager;
grant select, insert, update on scorecard to ats_hiring_manager;
grant select on application_scores to ats_recruiter, ats_hiring_manager;

-- Reporting: aggregates only. The views run with their owner's rights, so the underlying
-- personal data never needs to be granted.
grant select on funnel, stage_durations, time_to_hire, recruiter_fees_monthly, eo_shortlisting,
requisition_pipeline
to ats_reporting;

-- Nobody but the owner reads equal-opportunities answers directly.
revoke all on candidate_eo from public;
