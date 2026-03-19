# Stale Official DDSP Assets

These files were exported before the first-victim protocol was upgraded to:

- `stronger_academic_co_visitation_recommender`
- `topn_union`
- `victim_item_to_item_top_n = 50`
- `victim_history_decay = 0.85`

Do not use the current contents of this directory as stronger-victim official-DDSP evidence.

To reactivate this directory as a valid paper asset family, rerun the official first-victim DDSP comparison under:

- `Python>=3.10`
- `torch` available in the same interpreter

After that rerun, also regenerate:

- `artifacts/paper_tables/table_main_victim_official_ddsp_budget2.csv`
- `artifacts/paper_tables/table_main_victim_official_ddsp_budget3.csv`
- `artifacts/paper_tables/summary_paper_results_master.*`
