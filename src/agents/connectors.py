"""Connecteurs boutique.

- MemoryStore  : boutique en mémoire (tests, simulation).
- ShopifyStore : API Admin GraphQL de Shopify (urllib, aucune dépendance).
  À valider sur une boutique de développement avant le passage en mode live.

Interface commune :
    list_products() -> [{id, handle, title, price, status}]
    create_product(data) -> id
    update_price(id, price) -> None
    set_status(id, status) -> None            # "ACTIVE" | "DRAFT"
    list_orders(since: datetime) -> [{order_id, date, handle, quantity, revenue, refund}]
"""
import itertools
import json
import os
import urllib.request

MANAGED_TAG = "agent-managed"


class MemoryStore:
    def __init__(self):
        self.products = {}
        self.orders = []
        self._ids = itertools.count(1)

    def list_products(self):
        return [dict(id=i, **p) for i, p in self.products.items()]

    def create_product(self, data):
        pid = f"mem-{next(self._ids)}"
        self.products[pid] = {
            "handle": data["handle"], "title": data["title"],
            "price": data["price"], "status": data["status"],
        }
        return pid

    def update_price(self, pid, price):
        self.products[pid]["price"] = price

    def set_status(self, pid, status):
        self.products[pid]["status"] = status

    def list_orders(self, since):
        return [o for o in self.orders if o["date"] >= since.date().isoformat()]


class ShopifyStore:
    """Client minimal de l'API Admin GraphQL.

    Variables d'environnement :
      SHOPIFY_STORE        ex. ma-boutique.myshopify.com
      SHOPIFY_ADMIN_TOKEN  jeton d'une application personnalisée (scopes :
                           read/write_products, read_orders). Peut être injecté
                           par le proxy réseau de l'environnement : dans ce cas
                           laisser la valeur factice par défaut.
    """

    API_VERSION = "2025-01"

    def __init__(self, store=None, token=None):
        self.store = store or os.environ["SHOPIFY_STORE"]
        self.token = token or os.environ.get("SHOPIFY_ADMIN_TOKEN", "injected-by-proxy")
        self.url = f"https://{self.store}/admin/api/{self.API_VERSION}/graphql.json"

    def _gql(self, query, variables=None):
        body = json.dumps({"query": query, "variables": variables or {}}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST", headers={
            "Content-Type": "application/json", "X-Shopify-Access-Token": self.token,
        })
        with urllib.request.urlopen(req, timeout=30) as resp:
            out = json.loads(resp.read())
        if out.get("errors"):
            raise RuntimeError(f"Shopify : {out['errors']}")
        return out["data"]

    @staticmethod
    def _check(payload, key):
        errs = payload[key].get("userErrors") or []
        if errs:
            raise RuntimeError(f"Shopify {key} : {errs}")
        return payload[key]

    def list_products(self):
        q = """query($cursor: String) {
          products(first: 100, after: $cursor, query: "tag:%s") {
            pageInfo { hasNextPage endCursor }
            nodes { id handle title status variants(first: 1) { nodes { price } } }
          }}""" % MANAGED_TAG
        out, cursor = [], None
        while True:
            d = self._gql(q, {"cursor": cursor})["products"]
            for n in d["nodes"]:
                v = n["variants"]["nodes"]
                out.append({"id": n["id"], "handle": n["handle"], "title": n["title"],
                            "status": n["status"], "price": float(v[0]["price"]) if v else None})
            if not d["pageInfo"]["hasNextPage"]:
                return out
            cursor = d["pageInfo"]["endCursor"]

    def create_product(self, data):
        m = """mutation($product: ProductCreateInput!) {
          productCreate(product: $product) {
            product { id variants(first: 1) { nodes { id } } }
            userErrors { field message } } }"""
        product = {
            "title": data["title"], "handle": data["handle"],
            "descriptionHtml": data["body_html"], "productType": data["category"],
            "tags": [MANAGED_TAG, data["category"]], "status": data["status"],
        }
        p = self._check(self._gql(m, {"product": product}), "productCreate")["product"]
        self._set_variant_price(p["id"], p["variants"]["nodes"][0]["id"], data["price"])
        return p["id"]

    def _set_variant_price(self, pid, vid, price):
        m = """mutation($pid: ID!, $variants: [ProductVariantsBulkInput!]!) {
          productVariantsBulkUpdate(productId: $pid, variants: $variants) {
            userErrors { field message } } }"""
        self._check(self._gql(m, {"pid": pid, "variants": [{"id": vid, "price": f"{price:.2f}"}]}),
                    "productVariantsBulkUpdate")

    def update_price(self, pid, price):
        q = """query($id: ID!) { product(id: $id) { variants(first: 1) { nodes { id } } } }"""
        vid = self._gql(q, {"id": pid})["product"]["variants"]["nodes"][0]["id"]
        self._set_variant_price(pid, vid, price)

    def set_status(self, pid, status):
        m = """mutation($product: ProductUpdateInput!) {
          productUpdate(product: $product) { userErrors { field message } } }"""
        self._check(self._gql(m, {"product": {"id": pid, "status": status}}), "productUpdate")

    def list_orders(self, since):
        q = """query($cursor: String, $q: String) {
          orders(first: 100, after: $cursor, query: $q) {
            pageInfo { hasNextPage endCursor }
            nodes { name createdAt
              currentSubtotalPriceSet { shopMoney { amount } }
              totalRefundedSet { shopMoney { amount } }
              lineItems(first: 50) { nodes { quantity product { handle }
                originalTotalSet { shopMoney { amount } } } } } } }"""
        out, cursor = [], None
        filt = f"created_at:>={since.date().isoformat()}"
        while True:
            d = self._gql(q, {"cursor": cursor, "q": filt})["orders"]
            for o in d["nodes"]:
                lines = [li for li in o["lineItems"]["nodes"] if li["product"]]
                total = sum(float(li["originalTotalSet"]["shopMoney"]["amount"]) for li in lines) or 1.0
                refunded = float(o["totalRefundedSet"]["shopMoney"]["amount"])
                for li in lines:
                    rev = float(li["originalTotalSet"]["shopMoney"]["amount"])
                    out.append({
                        "order_id": o["name"], "date": o["createdAt"][:10],
                        "handle": li["product"]["handle"], "quantity": li["quantity"],
                        "revenue": rev, "refund": refunded * rev / total,
                    })
            if not d["pageInfo"]["hasNextPage"]:
                return out
            cursor = d["pageInfo"]["endCursor"]
