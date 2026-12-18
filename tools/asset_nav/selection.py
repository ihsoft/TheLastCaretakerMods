"""Bounded result pages for queries over stock and selected package providers."""

from operator import itemgetter


class PackagePage:
    """Keep stable order in each tier, counting even the rows outside the page."""

    def __init__(self, limit, owners):
        self.limit = limit
        self.owners = owners
        self.selected = []
        self.stock = []
        self.total = self.selected_total = 0

    def add(self, package, row):
        self.total += 1
        if self.owners and package and package.casefold() in self.owners:
            self.selected_total += 1
            if len(self.selected) < self.limit:
                self.selected.append(row)
        elif len(self.stock) < self.limit:
            self.stock.append(row)

    def result(self):
        rows = self.selected + self.stock[:self.limit - len(self.selected)]
        result = dict(results=rows, total=self.total, truncated=self.total > len(rows))
        if self.owners is not None:
            result["selectedTotal"] = self.selected_total
        return result


def page(items, limit, owners=None, package=itemgetter("package")):
    if owners is None:
        return dict(results=items[:limit], total=len(items), truncated=len(items) > limit)
    result = PackagePage(limit, owners)
    for item in items:
        result.add(package(item), item)
    return result.result()
