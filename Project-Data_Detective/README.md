# Data Detective

An intelligent CSV investigation workspace built with Python and Streamlit. Upload a dataset and Data Detective checks it for missing values, duplicates and outliers, scores its quality, draws interactive charts, and helps you clean and export the result.

## Features

- **Dashboard**: rows, columns, missing cells, duplicate rows and a 0–100 data quality score.
- **Data Explorer**: search columns, sort rows, and review the type, missing count and unique count of every column.
- **Quality Inspector**: missing values by column, duplicate records and constant columns.
- **Anomaly Detection**: numerical outliers found with the IQR method, with a box plot per column.
- **Visual Analytics**: 24 interactive chart types that adapt to the columns in your file.
- **Clean & Export**: remove duplicates, fill gaps with the median or most common value, then download a cleaned CSV and a JSON report.
- **Dataset Comparison**: compare an old and a new CSV and see new, deleted and modified records.
- **Feedback & Admin**: visitors submit feedback that is stored in a local SQLite database. A password-protected admin page lets you search, filter, review, delete and export it.
- **About**: app overview and creator details.

### Chart types

| Family | Charts |
| --- | --- |
| Comparison | Bar, Column, Grouped Bar, Stacked Bar, Radar |
| Trends | Line, Area, Candlestick |
| Distribution | Histogram, Box Plot, Violin Plot, KDE Plot |
| Relationship | Scatter, Bubble, Correlation Heatmap, Pair Plot |
| Part-to-Whole | Pie, Donut, Treemap, Sunburst, Waterfall |
| Flow & Special | Funnel, Sankey, Choropleth Map, Word Cloud |

## Getting started

### Requirements

- Python 3.10 or newer
- The packages listed in `requirements.txt`

### Install

```bash
git clone https://github.com/<your-username>/Data-Detective.git
cd Data-Detective
python -m pip install -r requirements.txt
```

### Run

```bash
python -m streamlit run app2.py
```

The app opens at `http://localhost:8501`. Upload a CSV from the sidebar to begin.

> If your main file has a different name, use that name in the command above.

## Optional files

- **`logo.png`**: place it next to the main file. It is used as the browser tab icon, the intro animation and the header and sidebar logo. Without it the app falls back to a 🔎 emoji.

## Admin feedback page

The **Admin Feedback** page is locked until you set a password. Create `.streamlit/secrets.toml` in the folder you run the app from:

```toml
ADMIN_PASSWORD = "choose-a-strong-password"
```

Then open **Admin Feedback** in the sidebar and sign in. After five wrong attempts the sign-in locks for one minute.

Feedback is saved in `feedback.db`, which is created automatically on first use.

> **Do not commit `secrets.toml` or `feedback.db`.** Both are listed in `.gitignore`.

## Project structure

```
Data-Detective/
├── app2.py              # the whole application (single file)
├── logo.png             # optional logo
├── requirements.txt     # Python dependencies
├── .gitignore
├── README.md
└── .streamlit/
    └── secrets.toml     # your admin password (not committed)
```

## Customising

Open the main file and edit the `CREATOR` block near the top. The sidebar credit, the version badge and the About page all read from it.

## Deployment notes

- **Streamlit Community Cloud**: set the main file path to your app file and paste the contents of `secrets.toml` into the app's **Secrets** settings. Local files such as `feedback.db` are wiped when the app restarts, so feedback is not permanent there.
- **Your own computer or server**: `feedback.db` persists, so this is the better choice if you need to keep feedback.
- **Vercel**: not supported, because Streamlit needs a long-running server.

## Built with

Python, Streamlit, pandas, NumPy, Matplotlib, Plotly, WordCloud and SQLite.

## Author

Created by **Vetriivel PM**.
