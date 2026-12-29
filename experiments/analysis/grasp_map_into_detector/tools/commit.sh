#!/usr/bin/env bash
# git add と commit を、index.lock の競合のときだけ 0.3 秒おきにやり直す。 commit.sh <本文> <経路...>
cd /home/ubuntu/slocal2/m2; MSG=$1; shift
for i in $(seq 40); do git add -- "$@" 2>${TMPDIR:-/tmp}/gmd_git_err && break; grep -q index.lock ${TMPDIR:-/tmp}/gmd_git_err || { cat ${TMPDIR:-/tmp}/gmd_git_err; exit 1; }; sleep 0.3; done
for i in $(seq 40); do git commit -q -m "$MSG" -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>" 2>${TMPDIR:-/tmp}/gmd_git_err && { git --no-pager log -1 --oneline; exit 0; }; grep -q index.lock ${TMPDIR:-/tmp}/gmd_git_err || { cat ${TMPDIR:-/tmp}/gmd_git_err; exit 1; }; sleep 0.3; done; exit 1
