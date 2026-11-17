# SQL Agentic System

A SQL agentic system that takes natural language instructions and converts them into SQL queries.
<br>Currently it can deal only with RDBs (Relational DataBase(s)).
<br>It can deal with all type of SQL languages types including : 

<hr>
!!! **Now [17/11/26]. It only supports DDL and normal queries (1, 3) onlyy** !!!
<hr>

1. Data Definition Language (DDL) :
Used to define and modify the database structure or schema. These commands create the blueprints of the database, such as tables, indexes, and constraints. DDL changes are structural and are typically 

2. Data Query Language (DQL)
Used exclusively for fetching and retrieving data from the database. While often grouped under DML by some textbook definitions, it is technically distinct because it does not alter the state of the database—it only reads it.

3. Data Manipulation Language (DML)
Used to manage and modify the actual data stored within the database objects. If DDL builds the house, DML manages the furniture inside.

4. Data Control Language (DCL)
Used to manage permissions and security for the database. It controls which users or roles are allowed to see or modify the data.

<hr>

## Setup

### Download requirements:
`pip install -r requirements.txt`

### Put your enviroment variables
.env example
``` .env
GROQ_API_KEY=
GEMINI_API_KEY=

# Database credentials
user=
password=
host=
port=
dbname=
```

