### Document Model

```mermaid
erDiagram
    CUSTOMERS {
        int _id PK
        string name
        int location_id "ref: locations._id"
    }

    LOCATIONS {
        int _id PK
        string city
        decimal latitude
        decimal longitude
        int country_id
    }

    ORDERS {
        string _id PK
        date order_date
        boolean canceled
        string country
        object customer "embedded ref: customer_id, name"
        array items "embedded ORDER_ITEM[]"
        object invoice "embedded: { code, created_at }"
        int total_items "computed"
        Decimal128 total_amount "computed"
    }

    PRODUCTS {
        string _id PK
        string stock_code
        string description
        int stock
    }

    ORDER_ITEM {
        string stock_code "FK ref products._id"
        string description "snapshot"
        int quantity
        Decimal128 unit_price "snapshot"
    }

    CUSTOMERS ||--o{ ORDERS : "places"
    LOCATIONS ||--o{ CUSTOMERS : "identifies"
    ORDERS ||--o{ ORDER_ITEM : "embeds"
    PRODUCTS ||--o{ ORDER_ITEM : "referenced by stock_code"
```


```mermaid
erDiagram
    CUSTOMERS {
        int _id PK
        string name
        int location_id "ref: locations._id"
    }

    LOCATIONS {
        int _id PK
        string city
        decimal latitude
        decimal longitude
        int country_id "ref: countries._id"
    }

    COUNTRIES {
        int _id PK
        string name
    }

    ORDERS {
        string _id PK
        date order_date
        boolean canceled
        string country "denormalized"
        object customer "embedded: { customer_id, name }"
        array items "embedded ORDER_ITEM[]"
        object invoice "embedded: { code, created_at }"
        int total_items "computed"
        Decimal128 total_amount "computed"
    }

    PRODUCTS {
        string _id PK
        string description
        int stock
    }

    ORDER_ITEM {
        string stock_code
        string description
        int quantity
        Decimal128 unit_price
    }

    CUSTOMERS ||--o{ ORDERS : "places"
    LOCATIONS ||--o{ CUSTOMERS : "identifies"
    COUNTRIES ||--o{ LOCATIONS : "contains"
    ORDERS ||--o{ ORDER_ITEM : "embeds"
    PRODUCTS ||--o{ ORDER_ITEM : "referenced by stock_code"
```