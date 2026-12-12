-- Source discovery queries run against local SQL Server (<SQL_SERVER_INSTANCE>, Windows auth)
-- Run with: sqlcmd -S "<SQL_SERVER_INSTANCE>" -E -C -N -W -i source_discovery_sqlserver.sql

-- Server and login check
USE master;
SELECT @@SERVERNAME AS server, @@VERSION AS version, SUSER_SNAME() AS login_user;

-- Databases on the instance
SELECT name, state_desc FROM sys.databases ORDER BY name;

USE AdventureWorks2022;

-- All tables with row counts
SELECT s.name AS schema_name, t.name AS table_name, SUM(p.rows) AS row_count
FROM sys.tables t
JOIN sys.schemas s ON s.schema_id = t.schema_id
JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY s.name, t.name
ORDER BY 1, 2;

-- Distinct column data types used by tables (drives the Snowflake type mapping)
SELECT DISTINCT ty.name AS data_type
FROM sys.columns c
JOIN sys.tables t ON t.object_id = c.object_id
JOIN sys.types ty ON ty.user_type_id = c.user_type_id
ORDER BY 1;
