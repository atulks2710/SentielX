from server.database import (
    connect_database,
    get_database,
    database_health,
    close_database
)

try:

    connect_database()

    print("\nDATABASE HEALTH:")
    print(database_health())

    database = get_database()

    print("\nAVAILABLE COLLECTIONS:")

    for name in database.list_collection_names():
        print("-", name)

finally:
    close_database()