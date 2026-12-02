CREATE EXTENSION IF NOT EXISTS btree_gist;
--> statement-breakpoint
ALTER TABLE "schedule_entries"
ADD CONSTRAINT "schedule_entries_room_no_overlap"
EXCLUDE USING gist (
  "room_id" WITH =,
  "semester_id" WITH =,
  ("day_of_week"::text) WITH =,
  tsrange(
    (DATE '2000-01-01' + "start_time"),
    (DATE '2000-01-01' + "end_time")
  ) WITH &&
)
WHERE ("status" <> 'cancelled');
--> statement-breakpoint
ALTER TABLE "schedule_entries"
ADD CONSTRAINT "schedule_entries_instructor_no_overlap"
EXCLUDE USING gist (
  "instructor_id" WITH =,
  "semester_id" WITH =,
  ("day_of_week"::text) WITH =,
  tsrange(
    (DATE '2000-01-01' + "start_time"),
    (DATE '2000-01-01' + "end_time")
  ) WITH &&
)
WHERE ("status" <> 'cancelled');
