"""Curated multi-question quizzes for skills that cannot be graded by running code in the sandbox.

Every quiz has six questions, so passing (80%) needs at least five right answers and one lucky guess proves nothing.
Answers about library or tool behaviour were checked by running them (pandas, NumPy, scikit-learn, XGBoost, Flask,
Git, LibreOffice for spreadsheet formulas) or against the official documentation (Microsoft for Excel and Power BI,
Docker, OpenAPI, scikit-learn, XGBoost, W3C). Check again when changing a question or after a major release.
"""

from __future__ import annotations

from zlib import crc32

DA, BE, ML = "data-analyst", "python-backend-developer", "junior-ml-engineer"
IDS = "abcd"


def q(topic: str, text: str, correct: str, wrong: tuple[str, str, str], why: str, code: str | None = None) -> dict:
    """One question. The right answer is written first here; its shown position is derived from the text."""
    options = list(wrong)
    options.insert(crc32(text.encode()) % 4, correct)
    return {"topic": topic, "text": text, "code": code, "options": options, "correct": options.index(correct),
            "why": why}


def quiz(slug: str, track: str, skill: str, title: str, description: str, objective: str, questions: list[dict],
         references: list[str], files: list[dict] | None = None, minutes: int = 12) -> dict:
    return {
        "slug": slug, "track": track,
        "spec": {
            "title": title, "description": description, "learning_objective": objective, "challenge_type": "quiz",
            "skill_slug": skill, "difficulty": 2,
            "instructions": f"Answer all {len(questions)} questions. Each has exactly one right answer. "
                            "You need at least 80% to pass.",
            "files": files or [], "time_estimate_minutes": minutes, "reference_concepts": references,
            "questions": [{"id": f"q{i}", "topic": x["topic"], "text": x["text"], "code": x["code"],
                           "options": [{"id": IDS[j], "text": o} for j, o in enumerate(x["options"])]}
                          for i, x in enumerate(questions, 1)],
            "rubric": [{"criterion": "Correct answers", "description": "Share of questions answered correctly.",
                        "weight": 1.0, "method": "exact"}],
            "hidden": {"answers": {f"q{i}": IDS[x["correct"]] for i, x in enumerate(questions, 1)},
                       "explanations": {f"q{i}": x["why"] for i, x in enumerate(questions, 1)}},
        },
    }


SHEET = """     A      B       C      D
1    Order  Region  Units  Price
2    1001   North   3      20
3    1002   South   5      10
4    1003   North   2      50
5    1004   East    4      25
6    1005   North   1      20
"""

DELIVERIES = """id,city,distance_km,minutes
1,Lahore,2,18
2,Lahore,3,22
3,Karachi,5,31
4,Karachi,6,35
5,Lahore,4,27
6,Karachi,7,410
7,Lahore,,20
8,Karachi,8,44
"""

QUIZZES: list[dict] = [
    # ======================================================== DATA ANALYST
    quiz("da-quiz-excel", DA, "excel", "Work out what the formulas return",
         "A small orders sheet and six everyday spreadsheet tasks.",
         "Read and write lookup, conditional and total formulas, and keep references correct when copying.", [
             q("Conditional sum", "What does =SUMIFS(C2:C6, B2:B6, \"North\") return?", "6", ("3", "11", "15"),
               "It adds Units only where Region is North: 3 + 2 + 1 = 6."),
             q("Sum of products", "What does =SUMPRODUCT(C2:C6, D2:D6) return?", "330", ("125", "1875", "15"),
               "It multiplies each pair and adds them: 60 + 50 + 100 + 100 + 20 = 330."),
             q("Lookup with no match", "What does =XLOOKUP(1009, A2:A6, B2:B6, \"Not found\") return?", "Not found",
               ("#N/A", "North", "0"),
               "1009 is not in the list, so XLOOKUP returns its fourth argument, if_not_found."),
             q("Copying a formula", "Cell G1 holds a tax rate. E2 contains =C2*D2*$G$1 and you copy it down to E5. "
               "What does E5 contain?", "=C5*D5*$G$1", ("=C5*D5*$G$4", "=C2*D2*$G$1", "=C5*D5*G4"),
               "References without $ move with the row; $G$1 stays fixed."),
             q("VLOOKUP column number", "What does =VLOOKUP(1003, A2:D6, 3, FALSE) return?", "2", ("50", "North", "3"),
               "Column 3 of A2:D6 is Units, and order 1003 has 2 units."),
             q("Pivot table totals", "Auto Refresh is off. You correct a number in the source table, but the PivotTable "
               "still shows the old total. What should you do?", "Refresh the PivotTable",
               ("Type the new total into the PivotTable", "Sort the source table again", "Change the number format"),
               "A PivotTable works from a stored copy of its source and shows changes only after a refresh, unless Auto "
               "Refresh is on."),
         ], ["SUMIFS", "SUMPRODUCT", "XLOOKUP", "absolute references", "PivotTable refresh"],
         [{"name": "orders sheet", "content": SHEET, "description": "Columns A to D, rows 1 to 6."}]),
    quiz("da-quiz-power-bi", DA, "power-bi", "Model data and write measures",
         "You are building a sales report with the tables Sales, Product, Customer and Date.",
         "Choose sound relationships, measures and Power Query steps in Power BI.", [
             q("Relationships", "Product has one row per product. Sales has many rows per product. Which relationship "
               "fits a star schema?", "One-to-many, from Product to Sales",
               ("Many-to-many between Product and Sales", "One-to-one between Product and Sales",
                "No relationship; copy the product columns into every visual"),
               "In a star schema a dimension table filters the fact table through a one-to-many relationship."),
             q("Measure or column", "Total sales must change when the user picks a year or region in a slicer. "
               "What should you create?", "A measure: SUM(Sales[Amount])",
               ("A calculated column that stores the grand total", "A text box with the total",
                "A new table with one row per slicer choice"),
               "Measures are calculated at query time in the current filter context."),
             q("Safe division", "Profit margin is [Profit] / [Sales], but some months have zero sales. Which measure "
               "returns blank for those months instead of an error or infinity?", "DIVIDE([Profit], [Sales])",
               ("[Profit] / [Sales] + 0", "SUM([Profit] / [Sales])", "ROUND([Profit] / [Sales], 2)"),
               "DIVIDE returns BLANK when the denominator is zero, unless you give another result."),
             q("Changing the filter", "A table visual has one row per Product[Color]. What does this measure show in "
               "the row for Blue?", "The sales amount of red products",
               ("Blank, because a row cannot be both blue and red", "The sales amount of blue products",
                "The sales amount of blue and red products together"),
               "A simple filter in CALCULATE replaces the existing filter on the same column.",
               "Red Sales = CALCULATE(SUM(Sales[Amount]), Product[Color] = \"Red\")"),
             q("Dates", "You want year-to-date totals with TOTALYTD. What should the model contain?",
               "A date table with one row for every day and no gaps",
               ("Only the days on which something was sold", "A text column with month names",
                "A separate Sales table for each year"),
               "Time intelligence functions need a date table with a continuous range of unique dates."),
             q("Power Query shape", "A budget file has one column per month (Jan, Feb, Mar, ...). You need the columns "
               "Month and Budget instead. Which Power Query step does this?", "Unpivot columns",
               ("Pivot column", "Merge queries", "Group by"),
               "Unpivoting turns column headers into rows of attribute and value."),
         ], ["star schema", "measures", "DIVIDE", "CALCULATE", "date tables", "unpivot"]),
    quiz("da-quiz-pandas", DA, "pandas", "Predict what the pandas code does",
         "Six short tasks from daily data work: grouping, joining, cleaning and reshaping.",
         "Group, merge, filter, fill missing values and reshape DataFrames correctly.", [
             q("Grouping with gaps", "What is the mean for region N?", "3.0", ("2.0", "NaN", "6.0"),
               "mean() skips missing values: (2 + 4) / 2 = 3.0.",
               "import numpy as np\nimport pandas as pd\n\ndf = pd.DataFrame({\n"
               "    \"region\": [\"N\", \"S\", \"N\", \"S\", \"N\"],\n    \"units\": [2, 5, np.nan, 1, 4],\n})\n"
               "print(df.groupby(\"region\")[\"units\"].mean())"),
             q("Rows after a join", "How many rows does result have?", "5", ("3", "4", "6"),
               "Customer 1 matches once for each of its 2 orders, customer 2 matches 2 rows, and customer 3 is kept "
               "without a match: 2 + 2 + 1 = 5.",
               "orders = pd.DataFrame({\"customer_id\": [1, 1, 2, 3]})\n"
               "customers = pd.DataFrame({\"customer_id\": [1, 2, 2], \"tag\": [\"a\", \"b\", \"c\"]})\n"
               "result = orders.merge(customers, on=\"customer_id\", how=\"left\")"),
             q("Two conditions", "Which line keeps the rows where units is above 1 and region is N?",
               "df[(df[\"units\"] > 1) & (df[\"region\"] == \"N\")]",
               ("df[df[\"units\"] > 1 and df[\"region\"] == \"N\"]", "df[df[\"units\"] > 1 & df[\"region\"] == \"N\"]",
                "df[(df[\"units\"] > 1) | (df[\"region\"] == \"N\")]"),
               "Combine conditions with & and put each one in parentheses. `and` raises an error on a Series."),
             q("Filling by group", "Fill missing units with the median of the same region. Which line is correct?",
               "df[\"units\"] = df[\"units\"].fillna(df.groupby(\"region\")[\"units\"].transform(\"median\"))",
               ("df[\"units\"] = df[\"units\"].fillna(df.groupby(\"region\")[\"units\"].median())",
                "df[\"units\"] = df[\"units\"].fillna(df[\"units\"].median())",
                "df[\"units\"] = df.groupby(\"region\")[\"units\"].transform(\"median\")"),
               "transform returns one value per original row, so it lines up with the column. The plain group median "
               "is indexed by region and does not line up. Assigning transform directly overwrites good values too."),
             q("Wide to long", "sales has the columns store, jan, feb, mar. You need the columns store, month, amount. "
               "Which call does it?", "sales.melt(id_vars=\"store\", var_name=\"month\", value_name=\"amount\")",
               ("sales.pivot(index=\"store\", columns=\"month\", values=\"amount\")",
                "sales.groupby(\"store\").sum()", "sales.set_index(\"store\").T"),
               "melt turns columns into rows."),
             q("Bad dates", "What does this print?", "1", ("0", "2", "It raises a ValueError"),
               "errors=\"coerce\" turns text that is not a date into NaT, and isna() counts it.",
               "s = pd.Series([\"2024-01-05\", \"unknown\"])\n"
               "print(pd.to_datetime(s, errors=\"coerce\").isna().sum())"),
         ], ["groupby", "merge", "boolean indexing", "transform", "melt", "to_datetime"]),
    quiz("da-quiz-numpy", DA, "numpy", "Shapes, broadcasting and views",
         "Read short NumPy snippets and say what happens.",
         "Use axes, broadcasting, masks and views correctly.", [
             q("Aggregating along an axis", "a has the shape (3, 4). What is the shape of a.mean(axis=0)?", "(4,)",
               ("(3,)", "(3, 4)", "(1,)"), "axis=0 averages over the 3 rows and leaves one value per column."),
             q("Broadcasting", "What happens when you add these arrays?", "ValueError: the shapes do not match",
               ("The result has the shape (3, 4)", "The result has the shape (3, 3)",
                "The result has the shape (4, 3)"),
               "Shapes are compared from the right: 4 and 3 differ and neither is 1. b[:, None] would work.",
               "a = np.ones((3, 4))\nb = np.array([1, 2, 3])\na + b"),
             q("Boolean mask", "What does this print?", "8", ("5", "11", "4"),
               "The mask replaces -1 and -2 with 0, so the sum is 3 + 0 + 5 + 0 = 8.",
               "a = np.array([3, -1, 5, -2])\na[a < 0] = 0\nprint(a.sum())"),
             q("Views", "What does this print?", "[ 1 99  3  4]", ("[1 2 3 4]", "[99  2  3  4]", "[99  3]"),
               "A basic slice is a view of the same memory, so changing b also changes a.",
               "a = np.array([1, 2, 3, 4])\nb = a[1:3]\nb[0] = 99\nprint(a)"),
             q("Integer arrays", "What does this print?", "[2 2 3]", ("[2.7 2.  3. ]", "[3 2 3]", "[1 2 3]"),
               "The array keeps its integer type, so 2.7 is cut to 2 when it is stored.",
               "a = np.array([1, 2, 3])\na[0] = 2.7\nprint(a)"),
             q("Scaling columns", "X has the shape (100, 3): 100 rows and 3 features. Which line gives every feature "
               "mean 0 and standard deviation 1?", "(X - X.mean(axis=0)) / X.std(axis=0)",
               ("(X - X.mean()) / X.std()", "(X - X.mean(axis=1)) / X.std(axis=1)",
                "X / X.max(axis=0)"),
               "axis=0 gives one mean and one standard deviation per feature."),
         ], ["axis", "broadcasting", "boolean indexing", "views", "dtype"]),
    quiz("da-quiz-eda", DA, "eda", "Explore a delivery dataset",
         "You receive eight delivery records and must describe them before anyone uses them.",
         "Spot anomalies, summarise with suitable statistics and avoid hasty conclusions.", [
             q("Suspicious value", "Which record most likely contains a recording error?", "id 6",
               ("id 1", "id 5", "id 8"), "410 minutes for 7 km does not fit: 8 km took 44 minutes."),
             q("Robust summary", "What is the median of minutes across all 8 records?", "29", ("75.875", "27", "31"),
               "Sorted: 18, 20, 22, 27, 31, 35, 44, 410. The median is (27 + 31) / 2 = 29."),
             q("Missing values", "What is the mean distance when the missing value is left out?", "5.0 km",
               ("4.375 km", "4.0 km", "6.0 km"),
               "The 7 known distances add up to 35, and 35 / 7 = 5.0. Dividing by 8 would treat the gap as 0."),
             q("Relationship", "Leave out ids 6 and 7. What can you say about distance and minutes?",
               "In this small sample, longer trips took more minutes",
               ("Distance and minutes are not related", "Longer trips took fewer minutes",
                "Every extra kilometre always adds exactly 5 minutes"),
               "Minutes rise with every step in distance, but not by a constant amount, and six rows are few."),
             q("Fair comparison", "Without id 6, Karachi deliveries still take longer on average than Lahore ones. "
               "What should you check before saying Karachi drivers are slower?",
               "Whether the Karachi trips are longer in distance",
               ("Whether Karachi has more records than Lahore", "Whether the median is also higher in Karachi",
                "Nothing; removing id 6 made the comparison fair"),
               "Karachi trips are 5 to 8 km and Lahore trips 2 to 4 km, so distance may explain the difference."),
             q("First chart", "You get 10,000 more records. Which chart best shows the spread of minutes and any "
               "extreme values?", "A histogram or box plot of minutes",
               ("A pie chart of minutes", "A line chart of minutes by id", "A table of the first 10 rows"),
               "Histograms and box plots show the distribution and outliers of one numeric column."),
         ], ["outliers", "median", "missing values", "confounding", "distributions"],
         [{"name": "deliveries.csv", "content": DELIVERIES, "description": "Eight delivery records."}]),
    quiz("da-quiz-business-metrics", DA, "business-analysis", "Turn business questions into numbers",
         "An online shop asks you six questions about its results.",
         "Calculate common metrics and choose KPIs that answer the question.", [
             q("Conversion rate", "The shop had 8,000 visits and 200 orders. What is the conversion rate?", "2.5%",
               ("4%", "25%", "0.25%"), "200 / 8,000 = 0.025 = 2.5%."),
             q("Churn", "A subscription service starts the month with 500 customers, gains 80 and ends with 530. What "
               "is the monthly churn rate, based on customers at the start?", "10%", ("6%", "16%", "9.4%"),
               "500 + 80 - 530 = 50 customers left, and 50 / 500 = 10%."),
             q("Choosing a KPI", "The owner asks: \"Do new customers come back?\" Which metric answers this best?",
               "Share of first-time buyers who order again within 60 days",
               ("Total number of orders per month", "Number of newsletter subscribers", "Average order value"),
               "It follows new customers only and measures whether they return in a fixed time."),
             q("Mix change", "Conversion is stable at 2% on mobile and 4% on desktop, yet total conversion fell from "
               "3.0% to 2.6%. What explains this?", "The share of mobile visits grew from 50% to 70%",
               ("The share of desktop visits grew from 50% to 70%", "Fewer people visited in total, with the same mix",
                "The average order value fell"),
               "0.5 x 2% + 0.5 x 4% = 3.0%, and 0.7 x 2% + 0.3 x 4% = 2.6%."),
             q("Sizing an opportunity", "Each month 10,000 carts are created and 70% are abandoned. The average order "
               "is $40. How much extra monthly revenue comes from recovering 5% of the abandoned carts?", "$14,000",
               ("$20,000", "$280,000", "$6,000"), "10,000 x 0.70 x 0.05 = 350 orders, and 350 x $40 = $14,000."),
             q("Unclear request", "A manager says: \"Make a report about how popular our app is.\" What should you do "
               "first?", "Ask which decision the report supports and agree how to measure \"popular\"",
               ("Collect every number the app records", "Report total downloads, because they are easy to get",
                "Copy the metrics a competitor publishes"),
               "A metric is only useful when it is tied to a decision and has an agreed definition."),
         ], ["conversion rate", "churn", "KPIs", "mix effects", "opportunity sizing"]),
    quiz("da-quiz-dashboards", DA, "dashboard-development", "Design a dashboard people can use",
         "You are designing dashboards for a delivery company.",
         "Match layout, charts and definitions to what users need to decide.", [
             q("What goes first", "The operations manager checks every morning whether deliveries are on time. What "
               "should be at the top of the page?", "On-time rate compared with the target, with its recent trend",
               ("A table of every delivery this year", "The total number of deliveries since the start",
                "A chart of all metrics on one axis"),
               "The most important question should be answered first, with context to judge the number."),
             q("Two different numbers", "Two dashboards show \"active customers\" as 210 and 340. What is the best "
               "lasting fix?", "Agree on one definition, document it and use it in both",
               ("Show the average, 275", "Delete the smaller number", "Rename both to \"customers\""),
               "Different definitions cause different numbers; a shared, documented metric removes the conflict."),
             q("Comparing parts", "Users need to compare the sales of 9 product lines precisely. Which chart fits "
               "best?", "A bar chart sorted by sales", ("A pie chart with 9 slices", "A 3D column chart",
                                                         "A gauge for each product line"),
               "People compare lengths from a common baseline more accurately than angles or 3D shapes."),
             q("Axis start", "A bar chart shows 96% and 98%, and its axis starts at 95%. What is the problem?",
               "The second bar looks three times as tall, though the values are close",
               ("Percentages cannot be shown as bars", "The bars should be in different colours", "There is no problem"),
               "Bars are read by their length, so the axis should start at zero: here 1 unit is drawn next to 3."),
             q("Slow page", "A page with 40 visuals takes a minute to load. What should you try first?",
               "Keep only the visuals users need and summarise the data before loading it",
               ("Split the 40 visuals into smaller ones", "Refresh the data more often",
                "Load every raw row, so nothing has to be summarised"),
               "Fewer visuals and pre-summarised data mean fewer and smaller queries."),
             q("Colour", "Status is shown only by red and green dots. Which change helps users who cannot tell these "
               "colours apart?", "Add a text label or a different icon for each status",
               ("Make the dots larger", "Use a lighter red and a lighter green", "Put the red dots first"),
               "WCAG 1.4.1 says colour must not be the only way to convey information."),
         ], ["visual hierarchy", "metric definitions", "chart choice", "WCAG 1.4.1 use of colour"]),
    quiz("da-quiz-analytical-thinking", DA, "analytical-thinking", "Reason from evidence",
         "Six situations where the first conclusion may be wrong.",
         "Break problems down, check data first and recognise confounders and base rates.", [
             q("Growth in context", "Support tickets doubled in a year. The number of users doubled too. What does "
               "this suggest about tickets per user?", "It stayed the same", ("It doubled", "It halved",
                                                                              "It grew four times"),
               "Twice the tickets divided by twice the users gives the same rate."),
             q("Cause or not", "Users who use the export feature stay longer. Can you conclude that the feature makes "
               "them stay?", "No. Keen users may both export more and stay longer; an experiment would test it",
               ("Yes, because the two go together", "Yes, if there are more than 1,000 users",
                "No, because features never affect how long users stay"),
               "A third factor can cause both. A randomised test separates cause from correlation."),
             q("Sudden drop", "This morning's report shows yesterday's sales 60% lower than usual. What should you "
               "check first?", "Whether all of yesterday's data has been loaded",
               ("Whether a competitor cut its prices", "Whether to start a discount today",
                "Whether the weather kept customers away"),
               "Incomplete data is quick to check and would make every later explanation pointless."),
             q("Base rates", "Of 1,000 orders, 20 are fraudulent. A check flags 90% of the fraudulent orders and 5% "
               "of the good ones. About what share of flagged orders is really fraudulent?", "27%",
               ("90%", "95%", "50%"),
               "18 fraudulent and 49 good orders are flagged, and 18 / 67 is about 27%."),
             q("Breaking it down", "Revenue = visitors x conversion rate x average order value. Revenue fell 10%, "
               "while visitors and average order value did not change. What happened?", "Conversion rate fell 10%",
               ("Conversion rate rose 10%", "Nothing; the data must be wrong", "Prices fell 10%"),
               "With two factors unchanged, the whole drop comes from the third."),
             q("Who is missing", "To learn why customers leave, a team surveys its current customers. What is the main "
               "problem?", "The people who left are not in the survey",
               ("Survey answers cannot be turned into numbers", "Current customers are too many to survey",
                "The survey should be sent more than once"),
               "This is survivorship bias: the group you want to learn about was filtered out."),
         ], ["rates", "confounding", "data checks", "base rates", "survivorship bias"]),
    # ======================================================== BACKEND
    quiz("be-quiz-git", BE, "git", "Solve everyday Git problems",
         "Six situations from working in a team repository.",
         "Use branches, merges, rebases and undo commands safely.", [
             q("Commits on the wrong branch", "You made 2 commits on main by mistake and have not pushed. You want "
               "them on a new branch, and main back at origin/main. Which commands do this?",
               "git switch -c feature; git switch main; git reset --hard origin/main",
               ("git reset --hard origin/main; git switch -c feature", "git switch -c feature; git push origin main",
                "git revert HEAD; git switch -c feature"),
               "The new branch keeps both commits, so main can then be reset. Resetting first would drop them from "
               "the branch."),
             q("Finishing a merge", "A merge stopped with a conflict in app.py. You edited the file and removed the "
               "conflict markers. What finishes the merge?", "git add app.py, then git commit",
               ("git merge --abort", "git checkout app.py, then git push", "git stash, then git commit"),
               "Staging the file marks the conflict as resolved, and the commit completes the merge."),
             q("Undoing a shared commit", "A commit that is already on the shared main branch broke the app. What is "
               "the safest way to undo it?", "git revert <commit>, then push",
               ("git reset --hard HEAD~1, then git push --force", "git checkout HEAD~1, then git push",
                "git commit --amend, then git push --force"),
               "revert adds a new commit that undoes the change, without rewriting history others already have."),
             q("Ignoring a tracked file", ".env was committed earlier. You added it to .gitignore, but Git still "
               "reports changes to it. What stops Git tracking it and keeps your local copy?",
               "git rm --cached .env, then commit", ("git rm .env, then commit", "git add .env, then commit",
                                                     "git clean -f"),
               ".gitignore has no effect on tracked files. --cached removes the file from Git only. The old secret "
               "is still in the history and should be changed."),
             q("Rebase result", "main has the commits A-B-C. feature was created at B and has the commits D-E. You are "
               "on feature and run git rebase main without conflicts. What is the history of feature?",
               "A-B-C-D'-E' (D and E are re-created on top of C)",
               ("A-B-D-E-C", "A-B-C-M, where M is a merge commit", "D-E-A-B-C"),
               "Rebase replays your commits on top of main as new commits, without a merge commit."),
             q("Fetch", "A teammate pushed to main. You run git fetch. What changes on your computer?",
               "origin/main is updated; your own branch and files stay the same",
               ("Your files are updated to the newest version", "Your unpushed commits are deleted",
                "Your commits are sent to the server"),
               "fetch only downloads. You still need to merge, rebase or pull."),
         ], ["reset", "merge conflicts", "revert", ".gitignore", "rebase", "fetch"]),
    quiz("be-quiz-flask", BE, "flask", "Predict how a Flask app responds",
         "Read small Flask routes and say what the client receives.",
         "Use routes, converters, status codes, blueprints and error handlers.", [
             q("Path converters", "What does GET /double/abc return?", "404 Not Found",
               ("200 with abcabc", "400 Bad Request", "500 Internal Server Error"),
               "The int converter only matches digits, so no route matches this address.",
               "@app.get(\"/double/<int:n>\")\ndef double(n):\n    return {\"result\": n * 2}"),
             q("Status code", "What does a valid POST with the JSON body {\"name\": \"Ada\"} return?",
               "Status 201 with JSON {\"name\": \"Ada\"}",
               ("Status 200 with JSON {\"name\": \"Ada\"}", "Status 201 with an empty body",
                "An error, because a dict cannot be returned"),
               "Flask turns a returned dict into JSON, and the second value sets the status code.",
               "@app.post(\"/users\")\ndef create_user():\n    data = request.get_json()\n"
               "    return {\"name\": data[\"name\"]}, 201"),
             q("Wrong method", "The only route for /items is declared with @app.get(\"/items\"). What does POST /items "
               "return?", "405 Method Not Allowed", ("404 Not Found", "403 Forbidden", "200 OK"),
               "The address exists, but not for this method."),
             q("Blueprint prefix", "At which address is this route available?", "/api/ping",
               ("/ping", "/health/ping", "/api/health/ping"),
               "url_prefix is put in front of every route of the blueprint. Its name is not part of the address.",
               "bp = Blueprint(\"health\", __name__, url_prefix=\"/api\")\n\n@bp.get(\"/ping\")\ndef ping():\n"
               "    return {\"ok\": True}\n\napp.register_blueprint(bp)"),
             q("Query parameters", "What is page for the request /items?page=abc?", "1",
               ("\"abc\"", "None", "Flask returns 400"),
               "If the conversion fails, get() returns the default.",
               "page = request.args.get(\"page\", default=1, type=int)"),
             q("Error handler", "A client opens an address that does not exist. Which status code does it receive?",
               "200", ("404", "500", "302"),
               "The handler does not give a status, so Flask uses 200. It should return ..., 404.",
               "@app.errorhandler(404)\ndef not_found(e):\n    return {\"error\": \"not found\"}"),
         ], ["URL converters", "status codes", "blueprints", "request.args", "error handlers"]),
    quiz("be-quiz-docker", BE, "docker", "Fix container problems",
         "A web app and its database run in containers. Six things need fixing or explaining.",
         "Build efficient images and connect, persist and secure containers.", [
             q("Build cache", "You change only app.py and rebuild. What happens to the pip install step?",
               "It is taken from the cache, because requirements.txt did not change",
               ("It runs again, because every step always runs", "It is skipped, so the packages are missing",
                "It runs again, because app.py is copied before it"),
               "A layer is rebuilt only if its own input or an earlier layer changed.",
               "FROM python:3.13-slim\nWORKDIR /app\nCOPY requirements.txt .\nRUN pip install -r requirements.txt\n"
               "COPY . .\nCMD [\"python\", \"app.py\"]"),
             q("Ports", "You run: docker run -p 8080:80 web. Which address opens the app on your computer?",
               "http://localhost:8080", ("http://localhost:80", "http://localhost:8000", "http://web:8080"),
               "The format is host port:container port."),
             q("Reaching the database", "In Docker Compose, the services web and db run on the default network. Which "
               "host name should web use for the database?", "db", ("localhost", "127.0.0.1", "web"),
               "Compose services reach each other by service name. localhost is the web container itself."),
             q("Lost data", "Each time the database container is removed and created again, its data is gone. What "
               "fixes this?", "Store the data directory in a named volume",
               ("Commit the container to an image once a day", "Publish the database port",
                "Set the container to restart automatically"),
               "A container's own writable layer is deleted with it. A volume lives on."),
             q("Unreachable app", "Inside its container, an app listens on 127.0.0.1:8000. It was started with "
               "-p 8000:8000, but the browser cannot reach it. What is the fix?", "Make the app listen on 0.0.0.0",
               ("Publish port 80 as well", "Add EXPOSE 8000 to the Dockerfile", "Start it with -p 127.0.0.1:8000:8000"),
               "127.0.0.1 only accepts connections from inside the container. EXPOSE is documentation; it does not "
               "change this."),
             q("Secrets", "A Dockerfile contains: ENV API_KEY=abc123. Why is this a problem?",
               "Anyone who gets the image can read the key",
               ("ENV values are lost when the container restarts", "The app cannot read ENV values at run time",
                "ENV values can be read only while the image is built"),
               "ENV values are saved in the image. Pass secrets when the container starts instead."),
         ], ["layer cache", "port publishing", "Compose networking", "volumes", "image secrets"]),
    quiz("be-quiz-api-documentation", BE, "api-documentation", "Improve an API's documentation",
         "Developers complain that your API documentation is incomplete. Fix it.",
         "Write accurate OpenAPI descriptions with parameters, responses, schemas and security.", [
             q("Path parameters", "What does the OpenAPI specification require you to add to this parameter?",
               "required: true", ("deprecated: false", "example: 42", "in: query"),
               "A path parameter must have required: true.",
               "paths:\n  /orders/{id}:\n    get:\n      parameters:\n        - name: id\n          in: path\n"
               "          schema:\n            type: integer"),
             q("Responses", "POST /users returns 201 on success, 409 if the email is taken and 422 for invalid input. "
               "What should the documentation list?", "All three, each with its response body",
               ("Only 201, because errors are the client's problem", "Only 201 and a note that errors may happen",
                "Only the errors, because success is obvious"),
               "Clients must handle the errors too, so known errors belong in the documentation."),
             q("Reusing a schema", "Five endpoints return the same User object. Where should its schema go?",
               "Once under components/schemas, referenced with $ref",
               ("Copied into each of the five endpoints", "In the description text of the API",
                "In a screenshot linked from each endpoint"),
               "One shared definition stays consistent when it changes."),
             q("Example and schema", "The schema says price is a number, but the example shows \"price\": \"12.50\". "
               "The API really returns 12.5. What should you change?", "The example, to 12.5",
               ("The schema, to string", "The API, to return a string", "Nothing; both mean the same"),
               "In JSON \"12.50\" is a string. Documentation must match what the API returns."),
             q("Breaking change", "Version 2 removes the field phone from a response. What should the documentation "
               "tell existing users?", "That it is a breaking change, from which version, and what to use instead",
               ("Nothing, because removed fields need no documentation", "Only that version 2 is available",
                "That phone is now optional"),
               "Clients that read the field will break, so they need notice and a way to move."),
             q("Security scheme", "What must a client send for this scheme?", "Authorization: Bearer <token>",
               ("X-API-Key: <token>", "Cookie: bearer=<token>", "?bearer=<token> in the address"),
               "An http scheme of type bearer uses the Authorization header.",
               "components:\n  securitySchemes:\n    login:\n      type: http\n      scheme: bearer"),
         ], ["OpenAPI parameters", "responses", "components and $ref", "breaking changes", "securitySchemes"]),
    quiz("be-quiz-architecture", BE, "backend-architecture", "Make sound design choices",
         "A small team is growing its online shop. Choose the design that fits each problem.",
         "Separate responsibilities and use caching, queues and queries appropriately.", [
             q("Layers", "A route function reads the request, calculates discounts and runs SQL. The same discount is "
               "now needed in a nightly job. What is the best change?",
               "Move the discount rule into a service function that both can call",
               ("Copy the discount code into the job", "Let the job send HTTP requests to the route",
                "Write the discount rule in SQL in both places"),
               "Business rules that do not depend on HTTP can be reused and tested on their own."),
             q("Slow work", "Sign-up takes 4 seconds, because it waits for a welcome email to be sent. What is the "
               "best fix?", "Put the email in a queue and let a background worker send it",
               ("Raise the request time limit", "Send the email before saving the user",
                "Show a progress message while the user waits"),
               "The user does not need to wait for work that can happen later."),
             q("Stale cache", "Product pages are cached for 10 minutes. After a price change, customers see the old "
               "price. What fixes this and keeps the cache useful?", "Clear the product's cache entry when it changes",
               ("Cache for 24 hours instead", "Remove caching everywhere", "Ask customers to reload the page"),
               "Invalidating on change removes stale data without giving up fast reads."),
             q("Repeated messages", "Your queue may deliver the same \"charge order 17\" message twice. How should the "
               "worker handle it?", "Record handled orders and skip an order that was already charged",
               ("Charge again, because each message is a new request", "Wait a minute before every charge",
                "Delete the queue after each message"),
               "With at-least-once delivery, handling a message twice must have the same effect as once."),
             q("Choosing an architecture", "Three developers start a new product and its needs are still unclear. "
               "Which starting point usually fits best?", "One application with clear internal modules",
               ("Microservices, each with its own database", "One module that holds all the code",
                "A separate serverless function for every endpoint"),
               "A modular monolith is simple to run and change, and modules can be split out later."),
             q("Too many queries", "A page lists 50 orders with one query, then runs one query per order to get its "
               "customer. How many queries run, and what is the fix?", "51; load the customers with a join or one "
               "extra query", ("50; add more memory", "2; nothing needs fixing", "100; cache the page forever"),
               "1 + 50 = 51. This is the N+1 query problem."),
         ], ["service layer", "background jobs", "cache invalidation", "idempotency", "modular monolith", "N+1 queries"]),
    quiz("be-quiz-deployment", BE, "deployment", "Ship an app without breaking it",
         "You are responsible for releasing a web API.",
         "Handle configuration, migrations, health checks and failed releases.", [
             q("Production password", "Where should the production database password be kept?",
               "In the hosting platform's environment variables or secret store",
               ("In the code, so every developer has it", "In the README, marked as private",
                "In a comment in the CI file"),
               "Secrets stay out of the repository and can differ per environment."),
             q("Renaming a column", "You must rename a database column while old and new versions of the app run side "
               "by side. Which plan is safe?", "Add the new column, write to both, copy old data, switch reads, then "
               "drop the old column", ("Rename it, then deploy the new code", "Deploy the new code, then rename it",
                                       "Drop the old column first, then add the new one"),
               "At every step both versions find the columns they need."),
             q("Readiness check", "When should a readiness check return success?",
               "When this instance can really serve requests, including its database connection",
               ("As soon as the process has started, before it can connect to anything",
                "Always, so that the platform never restarts it", "When there are no users online"),
               "Traffic is sent to instances that report ready, so the check must reflect that."),
             q("Failing tests", "In the CI/CD pipeline, 2 of 300 tests fail. What should happen?",
               "The deploy step does not run until the tests pass",
               ("Deploy, because more than 99% passed", "Delete the 2 tests and deploy",
                "Deploy at night, when fewer people notice"),
               "The pipeline is there to stop broken versions from reaching users."),
             q("Bad release", "Right after a release, the error rate jumps from 0.1% to 8%. What should you do first?",
               "Roll back to the previous version, then find the cause",
               ("Keep it live and add more logging to find the cause", "Release the next planned version early",
                "Raise the alert limit to 10%"),
               "Rolling back ends the damage to users; the cause can then be found calmly."),
             q("Works on my machine", "The app runs locally, but the server stops with ModuleNotFoundError: No module "
               "named 'httpx'. What is the most likely cause?", "httpx is missing from the dependency file",
               ("The server blocks outgoing HTTP requests", "httpx needs an API key in production",
                "The app listens on the wrong port"),
               "It was installed by hand locally. The server installs only what the file lists."),
         ], ["environment variables", "expand and contract migrations", "health checks", "CI/CD", "rollback"]),
    # ======================================================== ML
    quiz("ml-quiz-unsupervised", ML, "unsupervised-learning", "Use PCA, clustering and anomaly detection",
         "You have customer data without labels.",
         "Scale data, choose components and clusters, and interpret results carefully.", [
             q("Scaling before PCA", "You run PCA on age (18 to 90) and yearly salary (0 to 100,000) without scaling. "
               "What happens?", "The first component is almost only salary",
               ("Both features count equally", "PCA removes salary", "PCA stops with an error"),
               "PCA follows the largest variance, and salary has by far the largest numbers."),
             q("How many components", "explained_variance_ratio_ is [0.55, 0.25, 0.12, 0.08]. How many components do "
               "you need to keep at least 90% of the variance?", "3", ("1", "2", "4"),
               "0.55 + 0.25 = 0.80 is too little; adding 0.12 gives 0.92."),
             q("Inertia", "Why can you not choose k for k-means by taking the lowest inertia?",
               "The best possible inertia keeps falling as k grows, down to 0 with one cluster per point",
               ("Inertia is random and has no meaning", "Inertia only works for two clusters",
                "Inertia rises with every added cluster"),
               "More centres always fit the training points at least as well, so look for an elbow or use another "
               "measure."),
             q("Silhouette score", "A point has a silhouette value close to 0. What does this mean?",
               "It lies near the border between two clusters",
               ("It is at the centre of its cluster", "It is certainly in the wrong cluster",
                "The data contains no clusters at all"),
               "Values near 1 mean well inside a cluster, near 0 on a border, and negative values suggest a wrong "
               "cluster."),
             q("Anomaly detection", "You fit IsolationForest(contamination=0.01) on 10,000 rows. About how many "
               "training rows does it mark as anomalies?", "100", ("1", "1,000", "It depends only on the random seed"),
               "contamination sets the expected share: 1% of 10,000 is 100, even if the data has fewer real "
               "anomalies."),
             q("Checking clusters", "There are no labels. How should you judge whether customer clusters are useful?",
               "Check separation and stability, and whether the groups make sense for the business",
               ("Calculate the accuracy", "Accept them if the algorithm converged",
                "Choose the version with the most clusters"),
               "Accuracy needs true labels. Internal measures, repeat runs and domain knowledge are what you have."),
         ], ["PCA", "explained variance", "inertia", "silhouette", "IsolationForest"]),
    quiz("ml-quiz-scikit-learn", ML, "scikit-learn", "Use scikit-learn correctly",
         "Six questions about pipelines, encoders, tuning and scoring.",
         "Build pipelines and tune and score models without leaking data.", [
             q("Pipelines in cross-validation", "What does cross_val_score do with the scaler here?",
               "Fits it on the training part of each fold only",
               ("Fits it once on all the data", "Fits it on the validation part of each fold", "Skips it"),
               "The whole pipeline is refitted per fold, so the validation part never influences the scaling.",
               "model = make_pipeline(StandardScaler(), LogisticRegression())\ncross_val_score(model, X, y, cv=5)"),
             q("Parameter names", "Which key tunes C in GridSearchCV for this pipeline?", "\"clf__C\"",
               ("\"C\"", "\"clf.C\"", "\"LogisticRegression__C\""),
               "Use the step name, two underscores and the parameter name.",
               "Pipeline([(\"scale\", StandardScaler()), (\"clf\", LogisticRegression())])"),
             q("New categories", "A OneHotEncoder was fitted on the cities Lahore and Karachi. At prediction time it "
               "gets Multan. Which setting encodes it as all zeros instead of raising an error?",
               "handle_unknown=\"ignore\"", ("drop=\"first\"", "sparse_output=False", "categories=\"auto\""),
               "The default is handle_unknown=\"error\"."),
             q("Test data", "You scaled X_train with scaler.fit_transform(X_train). How do you scale X_test?",
               "scaler.transform(X_test)", ("scaler.fit_transform(X_test)", "scaler.fit(X_test)",
                                            "StandardScaler().fit_transform(X_test)"),
               "The test data must be scaled with the mean and standard deviation of the training data."),
             q("Cost of a search", "A grid has 3 values for one parameter and 4 for another. With GridSearchCV(cv=5) "
               "and the default refit, how many models are trained in total?", "61", ("12", "60", "35"),
               "3 x 4 x 5 = 60, plus one final fit on all the training data."),
             q("Input for ROC AUC", "y is 0 or 1. What should you pass to roc_auc_score as the scores?",
               "model.predict_proba(X_test)[:, 1]", ("model.predict(X_test)", "model.predict_proba(X_test)[:, 0]",
                                                     "model.score(X_test, y_test)"),
               "ROC AUC ranks by score, so it needs the probability of class 1, not hard labels."),
         ], ["Pipeline", "GridSearchCV", "OneHotEncoder", "transform", "ROC AUC"]),
    quiz("ml-quiz-xgboost", ML, "xgboost", "Train boosted trees sensibly",
         "You are tuning an XGBoost model for customer churn.",
         "Use early stopping, control overfitting and read feature importance with care.", [
             q("Early stopping", "What does early stopping need to work properly?",
               "A validation set that is not used for training",
               ("A higher learning rate", "The test set, so the final score looks better", "Only one tree"),
               "Training stops when the score on held-out data no longer improves. Using the test set would bias the "
               "final result."),
             q("Learning rate", "You lower learning_rate from 0.3 to 0.03. What do you usually need as well?",
               "More trees", ("Fewer trees", "Fewer rows", "Deeper trees only"),
               "Each tree now contributes less, so more boosting rounds are needed."),
             q("Overfitting", "Training AUC is 0.99 and validation AUC is 0.78. Which change is most likely to reduce "
               "this gap?", "Lower max_depth and raise min_child_weight",
               ("Raise max_depth", "Set min_child_weight to 0", "Train many more rounds without early stopping"),
               "Simpler trees that need more data in each leaf overfit less."),
             q("Rare positives", "The training data has 9,900 negative and 100 positive rows. Which typical starting "
               "value does the XGBoost documentation suggest for scale_pos_weight?", "99", ("0.01", "1", "9,900"),
               "The suggested value is negatives / positives: 9,900 / 100 = 99."),
             q("Missing values", "Some feature values are NaN. What does XGBoost's tree booster do by default?",
               "Learns at each split which side missing values should go to",
               ("Raises an error", "Deletes those rows", "Replaces them with the column mean"),
               "XGBoost supports missing values and learns a default direction during training."),
             q("Feature importance", "What does importance_type=\"weight\" count?",
               "How many times a feature is used to split",
               ("How much a feature causes churn", "The average improvement from its splits",
                "The number of missing values in the feature"),
               "The average improvement is \"gain\". Neither one shows cause and effect."),
         ], ["early stopping", "learning rate", "max_depth", "scale_pos_weight", "missing values", "importance types"]),
    quiz("ml-quiz-pipelines", ML, "ml-pipelines", "Make training reproducible",
         "A churn model lives in one notebook. The team wants to run it every day.",
         "Turn a notebook into a repeatable pipeline with recorded data, settings and checks.", [
             q("Different results", "The same code and data give a slightly different score on every run. What should "
               "you do first?", "Set and record the random seeds, including the one for the data split",
               ("Run it ten times and report the best score", "Use more training rows", "Round the score to one digit"),
               "Random splits and random model starts are the usual cause."),
             q("What to save", "The model was saved, but the fitted scaler was not, so production predictions are "
               "wrong. What prevents this?", "Save preprocessing and model together as one pipeline",
               ("Fit a new scaler on each request", "Remove scaling in production only",
                "Write the scaler's name in the README"),
               "One object guarantees that the same fitted steps run in training and in production."),
             q("Settings", "The learning rate is changed by hand in several notebook cells. What is the better "
               "approach?", "Keep settings in one config file and record it with each run",
               ("Write the best value in a comment", "Give each cell its own copy of the value",
                "Record only the final score"),
               "One recorded source shows exactly which settings produced which model."),
             q("Reproducing an old model", "You must rebuild the model from three months ago exactly. Which set of "
               "information do you need?", "Code version, data version, settings with seeds, and package versions",
               ("Code version and package versions", "Code version and settings with seeds",
                "Data version and the accuracy it had"),
               "A change in any one of them can change the model."),
             q("Hidden notebook state", "A notebook works for you, but a colleague gets an error in the first cells. "
               "What would have shown the problem?", "Restarting the kernel and running all cells from the top",
               ("Running only the last cell again", "Clearing the output of all cells", "Running the cells in the order you wrote them"),
               "Cells run out of order can depend on variables that no longer exist in the code."),
             q("Bad input", "One day the input file arrives without the column plan. What should the pipeline do?",
               "Check the columns at the start and stop with a clear error",
               ("Fill the column with zeros and continue silently", "Train on whatever columns are there",
                "Send yesterday's results without telling anyone"),
               "A clear, early failure is easier to fix than a model quietly trained on bad data."),
         ], ["random seeds", "pipeline artifacts", "configuration", "data versioning", "data validation"]),
    quiz("ml-quiz-deployment", ML, "ml-deployment", "Put a model into production safely",
         "A trained scikit-learn model must be served to a mobile app.",
         "Package, release and roll back a model service without surprises.", [
             q("Library versions", "The model was saved with one scikit-learn version, and the server has a newer one. "
               "What does the scikit-learn documentation say about loading it?",
               "It is not supported; use the same version as in training",
               ("It is supported, because newer versions can read all older files",
                "It is supported if both use the same Python version", "It is supported for linear models only"),
               "Pin the training versions in the server's image, or train again with the new version."),
             q("Slow predictions", "Each request loads the 200 MB model file and then predicts. How do you make this "
               "faster?", "Load the model once when the service starts",
               ("Raise the request time limit", "Ask the app to send fewer features",
                "Compress the model file, so it is unpacked on each request"),
               "The model stays in memory, so requests only pay for the prediction."),
             q("Shadow release", "What happens in a shadow deployment?",
               "The new model gets a copy of real requests, but users still get the old model's answers",
               ("Half of the users get the new model", "The new model is used only at night",
                "The old model is deleted first"),
               "It shows how the new model behaves on real traffic, without risk to users."),
             q("Different features", "In training, \"days since last order\" is counted in days. The service "
               "calculates it in hours. What is this problem called, and what prevents it?",
               "Training-serving skew; use the same feature code in both places",
               ("Overfitting; use a smaller model", "Class imbalance; collect more data",
                "Data drift; train the model more often"),
               "The model gets numbers with a different meaning than it learned from."),
             q("Going back", "A new model version gives poor answers. What makes a quick recovery possible?",
               "Keeping the previous model version stored and ready to switch back to",
               ("Overwriting model.pkl on every release, so there is only one file",
                "Training the old model again when it is needed", "Testing the new model once more"),
               "Versioned model files let you return to the last good one in minutes."),
             q("Model files from others", "A stranger sends you model.pkl to try. Why is it risky to load it with "
               "pickle?", "Loading a pickle file can run harmful code",
               ("It may have been trained on different features", "Pickle only stores text, so weights are lost",
                "It can only be opened by the person who saved it"),
               "Python's documentation warns to unpickle only data you trust."),
         ], ["version pinning", "model loading", "shadow deployment", "training-serving skew", "rollback", "pickle safety"]),
]
