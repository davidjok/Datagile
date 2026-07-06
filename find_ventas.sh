for db in metabase_staging_internal postgres postgres_datalive_staging template0 template1; do
    echo "DB: $db"
    docker exec postgres_staging psql -U staging_admin -d $db -c "\dt public.ventas"
    docker exec postgres_staging psql -U staging_admin -d $db -c "SELECT count(*) FROM public.ventas;" 2>/dev/null
done
