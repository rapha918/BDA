### ETL (Extract, Transform, Load)

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 400, "nodeSpacing": 50, "rankSpacing": 70}, "themeVariables": {"fontSize": "14px"}}}%%

flowchart LR

    subgraph EXTRACT["1. EXTRACT"]
        A["Online Retail.csv <br/> 541.409 lines"]
        B["Names.xlsx <br/> 18.239 lines"]
        C["World Cities.csv <br/> 44.961 lines"]
    end

    subgraph Transform["2. TRANSFORM"]
        subgraph Fase1["2.1 Fase 1"]
            Y["Clean text (trim, capitalize StockCode) and convert the price to cents (price_cents).<br/>
Remove: customer placeholder (−135,101), non-positive prices (−44), exact duplicates (−5,225) — 401,539 rows, 22,183 invoices. The “bad debt” and “zero quantity” steps are included in the code but do not remove anything. <br/>
Mark cancellations (canceled, invoices with a “C”). <br/>
Show complete invoices (seed 42) up to 100,000 rows - retail_sample.csv, 5,666 invoices."]
            X["clean_retail.py"]
        end

        

        subgraph Fase2["2.1 Fase 2"]
            XY["build_tables.py"]
            W["countries: distinct countries in the sample = 31. <br/>
locations: World Cities filtered by the countries in the sample, up to the 10 most populous cities per country = 283. <br/>
users: random unique names from Names + city in the primary country, weighted by population = 2,471. <br/>
products: most frequent description, current_price (latest price), and synthetic stock (1,000–10,000) = 3,419. <br/>
orders, invoices, and order_lines: one order per invoice, calculated totals, 1:1 invoice ratio—5,666 / 5,666 / 100,000."]
        end


    end

    subgraph LOAD["3. LOAD "]
        H["countries.csv <br/> 31 lines"]
        I["locations.csv <br/> 283 lines"]
        J["users.csv <br/> 2471 lines"]
        K["products.csv <br/> 3419 lines"]
        L["orders.csv <br/> 5666 lines"]
        M["invoices.csv <br/> 5666 lines"]
        N["order_lines.csv <br/> 100 000 lines"]

        G["Files"]
        U["load_mysql.py<br/>load_mongodb.py"]
        end


    A --> X
    B --> XY
    C --> XY

    X --> Y
    X --> XY


    XY --> W
    XY --> G

    G --> H
    G --> I
    G --> J
    G --> K
    G --> L
    G --> M
    G --> N
    H --> U
    I --> U
    J --> U
    K --> U
    L --> U
    M --> U
    N --> U
```
