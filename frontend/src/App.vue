<script setup lang="ts">
import { useWorkspace } from "./store";
import Workspace from "./Workspace.vue";
import LoginPanel from "./LoginPanel.vue";

const w = useWorkspace();
w.init();
</script>

<template>
  <Workspace v-if="w.username" />
  <LoginPanel v-else />
</template>
