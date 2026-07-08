-- Optional starter data matching the Pi roster.
insert into public.students (student_id, name, email, course_id) values
  ('1094846','Ayman Hanoun','ayman1532006@gmail.com','CEN425'),
  ('1091735','Ali Al Dhaheri','csc406.ali.1091735@gmail.com','CEN425'),
  ('1094004','Abdulrahman Tameem','crazyasscop@gmail.com','CEN425'),
  ('1093120','Khalid Al Mazrouei',null,'CEN425'),
  ('1092588','Saif Al Nuaimi',null,'CEN425'),
  ('1094571','Rashid Al Shamsi',null,'CEN425')
on conflict (student_id) do nothing;

insert into public.sessions (course_id, session_code, class_date, start_time) values
  ('CEN425','S1','2026-06-03','10:00'),
  ('CEN425','S2','2026-06-10','10:00')
on conflict (course_id, session_code) do nothing;

insert into public.registrations (student_id, registered, sample_count)
  select student_id, false, 0 from public.students
on conflict (student_id) do nothing;
