# Reference values for tests/test_ca.py, computed with FactoMineR (Lê, Josse & Husson 2008) and
# ca (Nenadić & Greenacre 2007). Run: Rscript tests/fixtures/ca_reference.R > tests/fixtures/ca_reference.json
# Data: smoke (Greenacre 1984, in package ca) and children (Lebart, Morineau & Warwick 1984, in FactoMineR).
suppressMessages({ library(FactoMineR); library(ca); library(jsonlite) })
m <- function(x) unname(as.matrix(x))
fm <- function(r) list(
  eig = unname(r$eig[, 1]),
  row = list(coord = m(r$row$coord), contrib = m(r$row$contrib), cos2 = m(r$row$cos2), inertia = unname(r$row$inertia)),
  col = list(coord = m(r$col$coord), contrib = m(r$col$contrib), cos2 = m(r$col$cos2), inertia = unname(r$col$inertia)))
data(smoke)
s <- CA(smoke, graph = FALSE)
sc <- ca(smoke)
data(children)
ch <- CA(children, row.sup = 14:18, col.sup = 6:8, graph = FALSE)
out <- list(
  versions = list(R = paste(R.version$major, R.version$minor, sep = "."), FactoMineR = as.character(packageVersion("FactoMineR")),
                  ca = as.character(packageVersion("ca"))),
  smoke = c(list(table = m(smoke), rows = rownames(smoke), cols = colnames(smoke)), fm(s),
            list(ca_package = list(sv = sc$sv, rowcoord = m(sc$rowcoord), colcoord = m(sc$colcoord)))),
  children = c(list(table = m(children[1:13, 1:5]), rows = rownames(children)[1:13], cols = colnames(children)[1:5],
                    row_sup_table = m(children[14:18, 1:5]), row_sup_names = rownames(children)[14:18],
                    col_sup_table = m(children[1:13, 6:8]), col_sup_names = colnames(children)[6:8]),
               fm(ch),
               list(row_sup = list(coord = m(ch$row.sup$coord), cos2 = m(ch$row.sup$cos2)),
                    col_sup = list(coord = m(ch$col.sup$coord), cos2 = m(ch$col.sup$cos2)))))
# Ward hierarchical clustering on all the factor coordinates, without k-means consolidation
hr <- HCPC(ch, nb.clust = -1, consol = FALSE, graph = FALSE)
hc <- HCPC(ch, nb.clust = 2, consol = FALSE, graph = FALSE, cluster.CA = "columns")
cl <- function(h) { d <- h$data.clust; setNames(as.list(as.integer(d$clust)), rownames(d)) }
out$children$hcpc_rows <- list(inert_gain = hr$call$t$inert.gain, within = hr$call$t$within, nb_clust = hr$call$t$nb.clust,
                               clusters = cl(hr))
out$children$hcpc_cols <- list(inert_gain = hc$call$t$inert.gain, within = hc$call$t$within, clusters = cl(hc))
cat(toJSON(out, digits = NA, auto_unbox = TRUE, pretty = TRUE))
