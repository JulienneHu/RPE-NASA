# RPE & NASA-TLX rating app (lab laptop)

    pip install -r requirements.txt
    streamlit run app.py

## Where ratings are saved
- Every **Confirm** saves to `data/ratings.db` (local SQLite, created automatically).
- **Backup:** each confirmed task is also kept in the open browser tab. The big **🏁 Finish** button
  in the sidebar downloads this participant + session as a CSV, even if the database fails.
  Click Finish at the end of every session (the tab backup is lost if the page is reloaded).
- Top-right **Export** downloads from the database: current participant (default) or all participants.

## Task orders
`task_orders.json` is built from Measurement.xlsx. After adding participants:

    python build_task_orders.py path/to/Measurement.xlsx

Session 1 = physical single (MVC order), then cognitive single (n-back order).
Session 2 = the 9 combined n-back x MVC tasks.

## CSV columns (one row per task)
participant_id, session, task, RPE (6-20), NASA_Mental, NASA_Physical, NASA_Temporal,
NASA_Performance, NASA_Effort, NASA_Frustration (1-21), base_task, is_retake, saved_at
